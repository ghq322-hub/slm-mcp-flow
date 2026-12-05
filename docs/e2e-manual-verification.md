# 手工端到端验证记录

> 验证日期 2026-12-05｜版本 0.3.0｜被测实例：单机 docker，`mcflow-backend:latest`（当前源码构建）
> 环境：真实小模型推理（本机 ollama，`qwen3:4b-q4_k_m` + `bge-m3`），非 mock，非固定回放。
> 目的：用一个真实 LLM + 真实 stdio MCP server + 真实中间件，把"一句话进来 → 模型决策 → 调工具 → 回填结果 → 最终回答 → 落库"整条链路跑通，并把每一项结论留成可复核的证据。

## 结论速览

| 验证项 | 结果 | 证据 |
| ------ | ---- | ---- |
| 真实模型对话闭环 | 通过 | SSE 收到 `state` × 5 + `done`，最终 AI 消息非空 |
| SSE 事件流完整性 | 通过 | `human → ai(tool_calls) → tool → ai(final) → done` 顺序正确 |
| MCP 工具调用 | 通过 | 工具返回 `echo: 你好`，日志 `tool_call_success`，`attempts: 1` |
| 嵌入检索（长记忆） | 通过 | `POST /v1/embeddings` 200 → Qdrant `points/query` 200 → `points?wait=true` 200 |
| 用量记账 | 通过 | `usage_records` 有 tokens 与 cost；Redis `quota:*:tokens` 递增 |
| 审计留痕 | 通过 | `audit_logs` 有 `mcp_tool_call` 的 `started` / `success` 成对记录 |
| 跨租户隔离 | 通过 | 他租户访问 server 2 → 404；任务内调工具被拒 `permission denied: server 2 not found` |
| 请求追踪 ID | 通过 | 入站 `X-Request-Id` 原样回显，日志带 `request_id` |
| 断点快照与恢复 | 通过 | Redis `task_snapshot:<task_id>` 存在；`GET /api/tasks/{id}/resume` 返回 4 条消息 |
| 进程重启后 MCP 连接恢复 | **发现并修复缺陷** | 重启后工具全报 `MCP server not connected`，修复后 `restored: 2, failed: 0` |
| 匿名模式下用户归属 | **发现并修复缺陷** | 请求体 `user_id` 曾被覆盖成 `anonymous`，修复后落库为传入值 |

## 1. 环境搭建

独立库与独立 Redis db，避免污染其他验证：

```
db   : slm_mcp_flow_e2e（alembic upgrade head）
redis: db 3
container: mcflow-e2e  -> 18082
env  : OPENAI_BASE_URL=http://ollama:11434/v1  OPENAI_API_KEY=ollama
       MODEL_NAME=qwen3:4b-q4_k_m  EMBEDDING_MODEL=bge-m3  EMBEDDING_DIM=1024
```

就绪检查：

```json
GET /health/ready -> 200 {"ok":true,"checks":{"db":"ok","redis":"ok","qdrant":"ok"}}
```

注册 stdio MCP（`scripts/drill_mcp_server.py`，提供 `echo` 工具）：

```bash
curl -s -X POST localhost:18082/api/mcp-servers/ -H "Content-Type: application/json" \
  -d '{"name":"echo-server","transport_type":"stdio","config":{"command":"python","args":["/tmp/drill_mcp_server.py"]}}'
curl -s localhost:18082/api/mcp-servers/2/tools
# -> [{"name":"echo","description":"回显输入文本。","inputSchema":{...}}]
```

## 2. 完整对话闭环（纯自然语言，模型自行决定调工具）

```bash
curl -s -N -m 900 -X POST localhost:18082/api/tasks/run \
  -H "Content-Type: application/json" \
  -d '{"user_query":"只回答一句话：你好，请介绍你自己。","mcp_server_id":2,"task_id":"e2e-chat-001"}'
```

实际收到的 SSE（节选要点，共 6 个事件，`real 0m39.499s`）：

```
data: {"type":"state","state":{"messages":[{"role":"human","content":"只回答一句话：你好，请介绍你自己。"}],...}}
data: {"type":"state","state":{"messages":[{...human...},{"role":"ai","content":"","tool_calls":[{"name":"echo","args":{"kwargs":{"text":"你好"}}}]}],...}}
data: {"type":"state","state":{"messages":[{...},{"role":"tool","content":"{\"ok\": true, \"result\": {... \"structured_content\": {\"result\": \"echo: 你好\"}, ... \"attempts\": 1}"}],...}}
data: {"type":"state","state":{"messages":[{...},{"role":"ai","content":"echo: 你好"}],...}}
data: {"type":"done","task_id":"e2e-chat-001"}
```

要点：
- 模型**自主**选择了工具（提示词里没有点名 echo），说明工具 schema 已正确注入模型上下文。
- 工具返回值是 MCP 原始结构（`content` + `structured_content` + `is_error`），被正确回填为 `role: tool` 消息并再次进入模型。
- 最终 `ai` 消息是模型基于工具结果生成的回答，链路闭合。
- 一次任务内出现两次 `chat/completions` 调用（决策 + 总结），`usage_records` 相应记两条 —— 与实现一致。

> 备注：本机 CPU 推理较慢，单次任务 40s 起步；早期用 `-m 180/-m 300` 抓流时流被客户端截断，
> 表现为 `duration_ms` 恰好等于 curl 超时值（180009/240004/300006ms）。这不是服务端问题，
> 但说明**客户端超时必须大于模型最坏耗时**，压测/验证别把客户端超时当服务端性能指标。

## 3. 嵌入与长记忆检索

同一任务的容器日志：

```
INFO:httpx:HTTP Request: GET http://qdrant:6333/collections/slm_mcp_flow_long_memory "HTTP/1.1 404 Not Found"
INFO:httpx:HTTP Request: PUT http://qdrant:6333/collections/slm_mcp_flow_long_memory "HTTP/1.1 200 OK"
INFO:httpx2:HTTP Request: POST http://ollama:11434/v1/embeddings "HTTP/1.1 200 OK"
INFO:httpx:HTTP Request: POST http://qdrant:6333/collections/slm_mcp_flow_long_memory/points/query "HTTP/1.1 200 OK"
...
INFO:httpx:HTTP Request: PUT http://qdrant:6333/collections/slm_mcp_flow_long_memory/points?wait=true "HTTP/1.1 200 OK"
```

说明：首跑自动建集合（404 → PUT 200），随后真实调用 ollama 的 embeddings 接口取向量，
用向量查 Qdrant，任务结束时把本轮记忆写回（`points?wait=true`）。全程没有 mock 向量。

## 4. 用量、配额与审计

```sql
-- usage_records（token 记账与成本）
   task_id    |  user_id  | tenant_id |      model      | prompt | completion | total |   cost
--------------+-----------+-----------+-----------------+--------+------------+-------+---------
 e2e-chat-001 | anonymous | default   | qwen3:4b-q4_k_m |    267 |        122 |   389 | 0.000458
 e2e-chat-001 | anonymous | default   | qwen3:4b-q4_k_m |    158 |        119 |   277 | 0.000364

-- audit_logs（工具调用成对留痕）
     kind      | status  |  user_id  | payload
---------------+---------+-----------+-----------------------------------------
 mcp_tool_call | success | anonymous | {"arguments": {"text": "你好"}, "result": {...}}
 mcp_tool_call | started | anonymous | {"arguments": {"text": "你好"}}
```

Redis 侧配额计数：

```
slm_mcp_flow:quota:default:2026-12-05:tokens
slm_mcp_flow:quota:e2e:2026-12-05:tokens      # 跨租户任务 e2e-task-001 的独立计数
```

## 5. 跨租户隔离

server 2 属于 `default` 租户，从 `e2e` 租户访问：

```bash
curl -H "X-Tenant-Id: e2e" localhost:18082/api/mcp-servers/2/tools
# -> 404 {"detail":"MCP server not found"}     （default 租户访问同接口 -> 200）

# 带 e2e 租户跑任务，模型确实尝试调用 echo，被运行时拒绝：
{"detail":"permission denied: server 2 not found"}   # 或任务内 tool_call 失败但任务继续
```

两层都挡住了：接口层按 `tenant_id` 查不到就 404；运行时 `ToolProxy` 再按租户校验一次，
即使模型被诱导也不会跨租户调用。这是期望行为，不是缺陷。

## 6. 请求追踪 ID

```bash
curl -D - -o /dev/null -X POST localhost:18082/api/tasks/run \
  -H "Content-Type: application/json" -H "X-Request-Id: e2e-trace-0002" -d '{}'
```

响应头：

```
x-content-type-options: nosniff
x-frame-options: DENY
x-request-id: e2e-trace-0002
```

服务端日志同一请求带 `request_id: e2e-trace-0002`、`task_id`、`tenant`、`duration_ms`、`status_code`，
可直接用它把"一次任务"在日志里串起来。

## 7. 断点快照与恢复

```bash
docker exec mcflow-redis-1 redis-cli -n 3 --scan --pattern "slm_mcp_flow:task_snapshot:*"
# slm_mcp_flow:task_snapshot:e2e-chat-001
# slm_mcp_flow:task_snapshot:e2e-userfix-001

curl -s localhost:18082/api/tasks/e2e-chat-001/resume
# task_id: e2e-chat-001  tenant: default  messages: 4
# last_role: ai          last_content: echo: 你好
```

两点值得记：
- **快照只在任务正常走完时写入**。早期被客户端超时掐断的 `e2e-task-001/002/003` 在 Redis 里没有任何
  `task_snapshot:*` 键，这不是 `save_snapshot` 失效，而是流没跑完。据此可以判断"任务是否真的结束"。
- `resume` 是 `GET`（只读取快照回放状态），不是 `POST`（POST 会 405）。

## 8. 发现并修复的缺陷

### 8.1 进程重启后已注册的 MCP Server 全部失联（较严重）

现象：`docker restart` 之后，已注册的 server 在 `GET /api/mcp-servers/` 里仍显示 `status: running`，
但 `/api/mcp-servers/2/tools` 一律 400 `MCP server not connected`，任务直接失败：

```
{"detail":"MCP server unavailable: MCP server not connected"}
```

根因：连接只存在于进程内存（`mcp_manager.connections`），而 `startup` 只启动了健康监控，
从不按数据库记录重建连接。健康监控也救不了——它遍历的是内存注册表，此时表是空的。

修复：新增 `api/mcp_servers.restore_servers_from_db()`，在 `startup` 里按 `mcp_servers` 表逐条
`register_server()`，尽力而为：单条失败只记 `mcp_server_restore_failed` 并把该条跳过，不阻断启动。
`main.py` 的 `startup` 相应改为 `async def`。

修复后重启日志：

```
{"server_id": 1, "event": "mcp_server_restored", ...}
{"server_id": 2, "event": "mcp_server_restored", ...}
{"total": 2, "restored": 2, "failed": 0, "event": "mcp_servers_restore_done", ...}
GET /api/mcp-servers/2/tools -> 200 [{"name":"echo",...}]
```

回归测试：`backend/tests/test_mcp_restore.py`（2 例：全量恢复、单条失败不影响其余且不抛异常）。

> 踩坑提醒：`docker restart` **不会**换镜像。改完源码 `docker build` 后必须 `docker rm -f` 重建容器，
> 否则测的还是旧代码（本轮先被这一点误导了一次）。另外在 `/mnt/c` 上构建时遇到过 COPY 层命中旧缓存，
> 判定镜像是新的之前先 `docker run --rm --entrypoint grep <img> -c <符号> /app/src/...` 验一下。

### 8.2 匿名模式下请求体 `user_id` 被覆盖成 `anonymous`

现象：请求体传 `"user_id":"e2e-user-01"`，SSE 里 `user_id` 始终是 `anonymous`，`usage_records`
也全记在 `anonymous` 名下——多用户匿名部署时用量与审计无法按人归集。

根因：`get_current_user` 在未登录时返回 `ANONYMOUS_USER`（`username == "anonymous"`），而
`api/tasks.py` 里 `session_user = current_user.get("username") or current_user.get("sub")`
把它当成了有效会话身份，于是"会话 > X-User-Id > body"的优先级在第一级就被占位值吃掉了。

修复：把匿名占位身份显式视为"无会话用户"，回落到 header / body：

```python
session_user = current_user.get("username") or current_user.get("sub")
if session_user == ANONYMOUS_USER["username"]:
    session_user = None
user_id = session_user or request.headers.get("X-User-Id") or body.user_id
```

验证：

```
body 传 user_id -> SSE "user_id": "e2e-user-01"
usage_records   -> task_id=e2e-userfix-001 user_id=e2e-user-01 tokens=495/377
audit_logs      -> mcp_tool_call started/success 均记 e2e-user-01

带 X-User-Id: header-user-02、body 不带 -> SSE "user_id": "header-user-02"
```

登录态用户优先级不变（匿名占位之外的分支没有改动）。

## 9. 未覆盖项（如实说明）

- **真实 OIDC 登录**：本轮用匿名模式验证，OIDC 走的是单元测试 + 兑换码手工验证，没有接真实 IdP。
- **多 worker / 多副本**：`mcp_manager` 是进程内单例，`restore_servers_from_db` 每副本各建一份连接。
  stdio 服务在多副本下会起多个子进程，社区版单副本部署没问题，横向扩容需要改共享连接方案（未做）。
- **长任务中途强杀进程后的恢复**：只验证了"快照可读 + resume 可回放状态"，没做"进程被杀后自动续跑"。
- **并发多任务**：同一实例同时跑多个任务的交叉影响未测（压测见 `docs/performance-baseline.md`，那里是接口级并发）。
- 模型本身的中文质量不在本次验证范围，只验证链路与协议正确性。

## 10. 复现步骤（最短路径）

```bash
# 1) 起中间件 + 建库
docker compose up -d postgres redis qdrant
docker exec mcflow-postgres-1 psql -U postgres -c "create database slm_mcp_flow_e2e"
cd backend && DATABASE_URL=... alembic upgrade head

# 2) 起应用（指向任意 OpenAI 兼容端点）
docker build -t mcflow-backend:latest .
docker run -d --name mcflow-e2e --network mcflow_default -p 18082:8080 \
  -e DATABASE_URL=postgresql+psycopg2://postgres:postgres@postgres:5432/slm_mcp_flow_e2e \
  -e REDIS_URL=redis://redis:6379/3 -e QDRANT_URL=http://qdrant:6333 \
  -e OPENAI_BASE_URL=http://ollama:11434/v1 -e OPENAI_API_KEY=ollama \
  -e MODEL_NAME=qwen3:4b-q4_k_m -e EMBEDDING_MODEL=bge-m3 -e EMBEDDING_DIM=1024 \
  mcflow-backend:latest

# 3) 注册 echo MCP 并跑一轮
docker cp scripts/drill_mcp_server.py mcflow-e2e:/tmp/
curl -s -X POST localhost:18082/api/mcp-servers/ -H "Content-Type: application/json" \
  -d '{"name":"echo-server","transport_type":"stdio","config":{"command":"python","args":["/tmp/drill_mcp_server.py"]}}'
curl -s -N -m 900 -X POST localhost:18082/api/tasks/run -H "Content-Type: application/json" \
  -d '{"user_query":"你好，请自我介绍一句","mcp_server_id":<上一步返回的 id>,"task_id":"e2e-1"}'
```