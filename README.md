# slm-mcp-flow — MCP Agent 编排框架（Phase 1 + 增强版 + Phase 3 生态商业化）

> 当前版本 **0.3.0**（2026-12-04）；版本变更与新增/修复记录见 [`CHANGELOG.md`](CHANGELOG.md)。
>
> **License: [Apache-2.0](LICENSE)** —— 本仓库为社区版，可自由用于内部使用、修改与商业部署；版权与第三方归属见 [`NOTICE`](NOTICE)。

## 授权与版本边界

- **社区版（本仓库，Apache-2.0）**：MCP 网关 + Agent 运行时编排闭环、RBAC、多租户隔离、配额限流、成本计量、长期记忆、可插拔插件体系，以及标准 OIDC 单点登录加固。
- **企业增值包（闭源，单独商业授权，不在本仓库）**：多 IdP 接入、SCIM 账号生命周期、群组→角色映射、多副本调度/故障转移/状态复制、企业级 SLA 与专属技术支持。`enterprise/` 目录仅为加载点与对接骨架占位，不含商业实现。
- **社区版 SSO 范围**：标准 OIDC 授权码登录、id_token JWKS 签名/iss/aud/exp 验签、nonce 绑定与身份映射公开扩展点；多 IdP 编排、SCIM provisioning、外部群组到本地角色的映射属企业版。
- **社区版高可用范围**：就绪/存活探针、会话与状态外置 Redis、stdio sidecar 水平扩展预留；集群调度、故障转移与跨副本状态复制属企业版。

面向企业的 MCP 网关 + Agent 运行时编排框架。主干闭环：
MCP 服务注册 → 工具发现 → LLM 工具调用循环 → 重试/降级 → 审计落库 → 快照断点恢复 → 长期记忆召回；
内置轻量 RBAC 角色授权、Token 成本计量报表，并在本期补齐：**可视化工作流画布、多租户隔离、标准 OIDC 登录加固、高可用就绪探针与水平扩展预留**；
Phase 3 进一步提供**可插拔插件体系（自定义校验器 / 成本策略）**与**开源版 / 企业版能力矩阵**。

## 技术栈

- 后端：Python 3.11 + FastAPI + LangGraph + MCP SDK + SQLAlchemy + Redis + Qdrant + PyJWT
- 前端：React 18 + Vite + TypeScript + axios + reactflow
- 依赖中间件：PostgreSQL、Redis、Qdrant

## 目录结构

```
slm-mcp-flow/
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── src/slm_mcp_flow/
│       ├── main.py                 # FastAPI 入口：CORS、异常处理、路由注册、启动种子角色
│       ├── config.py               # 配置中心（重试、单价、连接池、OIDC/JWT）
│       ├── rbac.py                # RBAC 服务：按租户解析角色与工具授权
│       ├── security/auth.py       # 内部会话 JWT 签发/校验与当前用户依赖
│       ├── db/                     # SQLAlchemy 模型、会话、租户解析
│       ├── mcp_gateway/            # MCP 连接管理 + 工具代理（重试/降级/审计）
│       ├── agent_runtime/          # LangGraph 运行时、快照、记忆、计费
│       ├── api/                    # REST / SSE 接口（mcp/tasks/audit/rbac/usage/workflows/auth/health）
│       └── utils/                  # 日志、脱敏
└── frontend/
    ├── Dockerfile
    └── src/
        ├── lib/                    # axios 实例、SSE 流解析、租户、登录态
        ├── pages/                  # 调试对话 / MCP 管理 / 工作流画布 / 权限管理 / 成本报表 / 审计日志
        └── types/
```

## 一、快速启动（Docker Compose）

1. 复制环境样例并按需修改模型端点：

```bash
cp .env.example backend/.env
```

把 `OPENAI_BASE_URL` 指向一个 **OpenAI 兼容** 的模型端点（vLLM、Qwen Server、OpenAI、任意兼容网关均可），`MODEL_NAME` 填对应模型名。

2. 一键拉起全部服务：

```bash
docker compose up --build
```

- 前端控制台：http://localhost:5173
- 后端 API：http://localhost:8080
- 存活探针：http://localhost:8080/health/live
- 就绪探针：http://localhost:8080/health/ready（检查 DB / Redis / Qdrant 连通）

> 数据库迁移提示：本期新增了 `tenant_id` 等非空列。`create_all` 不会自动给旧表补列，**旧库请先清空重建**（开发环境直接 `docker compose down -v` 后重新 up）。

## 二、本地开发（不用 Docker）

### 后端

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -e .
# 先自行启动 postgres / redis / qdrant，并按 backend/.env 调整连接串
# 执行数据库迁移（生产环境以此为准；开发兜底自动建表仅便于本地联调）
alembic upgrade head
uvicorn slm_mcp_flow.main:app --host 0.0.0.0 --port 8080 --reload
```

> 数据库迁移由 Alembic 管理：新增/修改模型后生成增量 revision（`alembic revision --autogenerate -m "..."`），
> 升级 `alembic upgrade head`，回滚 `alembic downgrade -1`。禁止手改已上线表结构。

**依赖锁定**：生产安装建议使用锁定文件。在 Linux / CI 环境执行 `pip-compile pyproject.toml -o requirements-lock.txt`
生成锁文件，镜像内 `pip install -r requirements-lock.txt`。锁文件不要在 Windows 本地生成后提交——
`pywin32` 等 `sys_platform=='win32'` 专属依赖会被无条件锁入，导致 Linux 镜像构建失败。

### 前端

```bash
cd frontend
npm install
npm run dev
```

### 测试与依赖审计

```bash
# 后端：默认只跑单元测试（排除 integration）；集成测试需 PG/Redis/Qdrant
cd backend
pytest -q                      # 等价 -m 'not integration'
pytest -m integration -q

# 前端：Vitest 单元测试 + 生产构建
cd frontend
npm test
npm run build

# 依赖漏洞扫描
pip-audit                      # 后端
npm audit --omit=dev           # 前端生产 dependencies（dev 工具链告警不进生产包）
```

> 测试按 `unit` / `integration` 划分 marker；集成夹具、已落地用例与手工 E2E 范围见
> `backend/tests/integration/README.md`。CI 门禁定义在 `.github/workflows/ci.yml`。

## 生产部署加固清单（上线前必做）

> 完整拓扑、安装、备份恢复与升级回滚步骤见 [`docs/production-deployment.md`](docs/production-deployment.md)。
> 下列项对应 `backend/.env` 配置；启动时若仍使用开发默认值，后端会在日志输出 `insecure_default_jwt_secret` / `anonymous_access_enabled` 告警。

1. **覆盖 JWT 会话密钥**：把 `JWT_SECRET` 换成随机长串（建议 ≥32 字节，如 `openssl rand -hex 32`），切勿保留 `dev-insecure-change-me`；否则内部会话令牌可被伪造。
2. **关闭匿名访问并启用 OIDC**：生产设 `ANONYMOUS_ALLOWED=false`、`OIDC_ENABLED=true`，填好 discovery / client / redirect；保持 `OIDC_VERIFY_SIGNATURE=true`，不要在生产关闭签名与 iss/aud 校验。
3. **收紧 CORS**：`CORS_ORIGINS` 只列实际前端来源域名，禁止使用 `*`；开启凭证后不允许通配源。
4. **数据面不直暴公网**：PostgreSQL / Redis / Qdrant 不对外发布端口；后端经反向代理或网关暴露并强制 HTTPS，配置安全响应头与 `Secure`/`HttpOnly`/`SameSite` Cookie 属性。
5. **数据库与缓存口令**：使用强口令与最小权限账号，不复用 Compose 默认口令。
6. **模型端点与密钥**：`OPENAI_BASE_URL` 指向受控模型网关；`OPENAI_API_KEY` 由密钥管理注入，不写入仓库、不提交 `.env`（`.env` 已在 `.gitignore`）。
7. **配额与限流**：按租户设置 `QUOTA_DAILY_CALLS` / `QUOTA_DAILY_TOKENS` / `RATE_LIMIT_PER_MINUTE`，生产不要保留 `-1`（不限）。
8. **依赖与许可**：定期升级后端/前端依赖，发布前按 [`NOTICE`](NOTICE) 复核第三方开源许可，关注安全公告。
9. **审计与日志**：留存 OIDC 登录审计与工具调用审计；生产按需要调整 `LOG_LEVEL`，避免把密钥、请求体等敏感信息写入日志。
10. **企业功能边界**：多 IdP、SCIM 账号生命周期、集群调度/故障转移/状态复制、企业 SLA 与专属支持不在开源包内；占位开关不能作为生产能力承诺，需要时应取得企业版授权。

## 三、演示流程：注册 filesystem MCP 并让 Agent 读文件

1. 准备一个测试目录，例如 `/tmp/slm-mcp-flow-files`（Windows 可用 `C:\tmp\slm-mcp-flow-files`），放一个 `hello.txt`。

2. 打开前端「MCP 管理」，注册一个 stdio 类型服务：

   - 名称：`filesystem`
   - 传输方式：`stdio`
   - 命令：`npx`
   - 参数：`-y,@modelcontextprotocol/server-filesystem,C:\tmp\slm-mcp-flow-files`
   - 工具白名单：留空（全部放行）

   等价的 API 请求：

```bash
curl -X POST http://localhost:8080/api/mcp-servers \
  -H "Content-Type: application/json" \
  -H "X-Tenant-Id: default" \
  -d '{
    "name": "filesystem",
    "transport_type": "stdio",
    "config": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\tmp\\slm-mcp-flow-files"],
      "env": {}
    },
    "allowed_tools": null
  }'
```

3. 在「MCP 管理」点击「查看工具」，确认拉到 `read_file` / `list_directory` 等工具。

4. 进入「调试对话」：
   - MCP Server ID 填上一步注册得到的 ID（默认 `1`）
   - 用户 ID 留空或填一个用户名（配合权限管理使用）
   - 提问：`列出测试目录里的文件，并读取 hello.txt 的内容`
   - 发送后观察 SSE 事件流：LLM 输出 `tool_calls` → 调用 MCP 工具 → 工具结果回传 LLM → 给出最终回答。

5. 再次发送新问题时，上一轮的 `task_id` 会被自动回填；中断后可凭 `task_id` 调「仅恢复快照」继续会话。

## 四、RBAC 权限演示

1. 打开「权限管理」→ 新增用户（如 `alice`，归属当前租户）。
2. 勾选角色并保存：内置 `admin`（全部工具权限）、`operator`、`viewer`。
3. 在「新增工具授权」中为某角色绑定工具（可限定 Server ID，留空为该租户内全局授权）。
4. 回到「调试对话」，用户 ID 填 `alice`：
   - 未授权工具会在审计中标记 `degraded`，并返回「当前用户无权调用该工具」的降级消息，不会中断会话。
   - 当前租户未配置任何授权记录时，RBAC 视为未启用，向后兼容放行（仍受服务级白名单约束）。

## 五、成本报表演示

- 每轮 LLM 调用自动记录输入/输出 tokens 与成本（单价见 `.env` 的 `PRICE_INPUT_PER_M` / `PRICE_OUTPUT_PER_M`，按每百万 token 计）。
- 打开「成本报表」查看汇总卡片、按天/用户/工具分组的用量与成本，以及最近明细；数据按当前租户隔离。

## 六、本期四项增强

### 6.1 可视化工作流画布（A）

- 前端基于 ReactFlow 提供开始 / 大模型 / MCP 工具 / 条件分支四类节点，点击追加、手柄连线。
- 模板（nodes/edges JSON）持久化到后端 `workflow_templates` 表，支持保存、加载、新建。
- 画布可直接「试运行」当前模板，由通用 DAG 解释器按节点类型与连线调度（见 6.5）。

### 6.2 多租户隔离（B）

- 租户由请求头 `X-Tenant-Id` 解析，缺省 `default`；前端导航栏可切换租户，axios 与 SSE 请求自动带头。
- MCP 服务、审计日志、用量记录、RBAC 用户/授权、工作流模板均按 `tenant_id` 过滤与落库；跨租户不可见、不可调用。
- 角色定义（admin/operator/viewer）为全局共享，授权关系按租户隔离。

### 6.3 SSO / OIDC 登录（C）

- 接口：`/api/auth/config`（是否启用）、`/api/auth/login`（跳转授权）、`/api/auth/callback`（code 换 token 并签发内部会话 JWT）、`/api/auth/me`、`/api/auth/logout`（吊销会话）。
- 未配置 `OIDC_CLIENT_ID` 或 `OIDC_ENABLED=false` 时降级匿名演示；启用后可通过 `ANONYMOUS_ALLOWED` 控制是否强制登录。
- 会话使用内部 HS256 JWT（`JWT_SECRET` 签名），用户 claims 落 Redis（带 jti），可跨实例共享；登出即删 Redis 会话实现吊销。
- 外部 `id_token` 默认经 JWKS 校验签名，并核对 `iss`（`OIDC_ISSUER` 或 discovery issuer）、`aud`（=client_id）与 `exp`；`OIDC_VERIFY_SIGNATURE=false` 仅用于本地联调，会跳过签名与声明校验，不可用于生产。JWKS 地址可取 discovery `jwks_uri`，或用 `OIDC_JWKS_URL` 覆盖。

### 6.4 高可用与集群化（D）

- 就绪探针 `/health/ready` 分别检查 DB / Redis / Qdrant，依赖不可用时返回 503。
- 数据库连接池参数外置（`DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_RECYCLE`），`pool_pre_ping` 开启。
- 任务快照存 Redis、长期记忆存 Qdrant，会话状态可跨实例共享；compose 已为 backend 预留多副本注释与健康检查。

**多实例说明**：`local` 模式下 stdio 子进程仍是实例内本地状态，多副本部署时同一 stdio 服务需粘性会话；`sidecar` 模式已落地为 HTTP 客户端，把子进程拉起/回收委托给独立部署的 sidecar 服务（见 6.5），配合远程 SSE 桥接即可水平扩展。OIDC `state` 与会话已外置 Redis，可跨实例共享。

### 6.5 本轮增强：Redis 会话、配额限流、DAG 引擎、SLA 监控

**状态/会话外置 Redis**
- 任务快照、OIDC `state`、登录会话统一走 Redis 命名空间（`slm_mcp_flow:task_snapshot:` / `slm_mcp_flow:oidc:state:` / `slm_mcp_flow:session:`）。
- 会话带 jti 落 Redis，`/api/auth/logout` 删除会话完成吊销；旧的进程内 state 缓存已移除。

**租户配额与限流**
- 每分钟请求限流基于 Redis ZSET 的 60s 滑动窗口（清理窗口外成员后计数），每日调用次数配额按自然日记账，超限返回 429；Token 总量按日记账并在报表展示余量。
- 全局配置：`QUOTA_DAILY_CALLS` / `QUOTA_DAILY_TOKENS` / `RATE_LIMIT_PER_MINUTE`（-1 不限）；查询接口 `GET /api/usage/quota`。
- 租户覆盖：`tenant_quotas` 表按租户覆盖上述三项阈值，字段为 NULL 表示继承全局默认；读取优先级为「租户覆盖 > 全局默认」。管理接口：`GET /api/quota/overrides`、`PUT /api/quota/overrides`（upsert 当前租户覆盖，空值=继承）、`DELETE /api/quota/overrides/{tenant_id}`（删除覆盖、回退全局）。前端「成本报表」页提供覆盖编辑与清除面板。

**通用 DAG 执行引擎**
- `agent_runtime/dag_engine.py` 按边调度 `start / llm / tool / condition / subgraph / loop` 节点；condition 节点按 `variable + op(eq/contains/gt/lt/default) + value` 选择 true/false 出边。
- 同层就绪节点并发执行（`asyncio.gather` fan-out），非条件节点多条出边并行展开；多前驱 join 节点等待全部前驱完成后再调度；条件节点仍单选分支。保留防环步数上限（20 步）。
- `subgraph` 节点递归执行内联嵌套子图并共享上下文；`loop` 节点重复执行 body 子图，直到退出条件成立或达 `max_iterations`（默认 10 次）。loop 每轮把当前迭代次数写入 `variables['__iteration']`（从 1 起），循环体写入的 `variables` 在迭代间保留；可选 `output_var` 把最终 `last_output` 回写到指定变量供外层取用。
- 前端画布三栏布局：左侧节点面板、中间画布、右侧节点配置面板；选中节点后按类型编辑 llm 提示词、tool 服务/工具/参数、condition 变量/比较/值；subgraph 与 loop 的内联子图/循环体由 `NestedDefinitionEditor` 组件以嵌套节点-边列表可视化编排。
- 入口 `POST /api/workflows/run`，SSE 逐节点下发 `node_start / node_end / done / error` 事件。
- 模板版本与灰度：每条模板带 `version / status(draft|published|archived) / gray_percent / published_at`；支持发布（可设 0-100 灰度比例）、归档、克隆为新版本草稿。运行时 `template_id` 跑指定版本；按 `name` 选择已发布版本时，按请求哈希落桶命中灰度版本，否则回退主版本。
- tool 节点 config：`{ server_id, tool_name, arguments }`；condition 节点 config：`{ variable, op, value }`；subgraph：`{ definition }`；loop：`{ definition, max_iterations, condition, output_var? }`。变量取值优先级：嵌套 `variables` > 顶层上下文键 > `last_output`。并行分支共享上下文，`variables` 按工具名写入互不冲突，`last_output/messages` 按完成先后覆盖。

**SLA 指标与告警**
- 每次工具调用记录耗时与状态（success / error / timeout / degraded / permission）落 `tool_metrics`；超时记 critical、普通失败记 warn、慢调用（超过 `SLA_SLOW_MS`）记 warn，写入 `alert_records`。
- 失败聚合告警：按 `(租户, 服务, 工具)` 统计连续失败次数，达 `FAILURE_ALERT_THRESHOLD`（默认 3）才生成一条聚合告警；未恢复前同键只更新该告警的连续次数、不逐条刷屏；成功调用后计数清零。慢调用仍逐条记录。
- 跨副本共享：连续失败计数与活跃聚合告警 id 存 Redis（`slm_mcp_flow:alert:fail:` / `slm_mcp_flow:alert:active:`），多副本共享同一份状态；Redis 不可用时回退进程内字典兜底，不阻断主流程。
- 接口：`GET /api/monitoring/metrics`、`GET /api/monitoring/alerts?only_unacked=`、`POST /api/monitoring/alerts/{id}/ack`。
- stdio 进程监管抽象 `mcp_gateway/stdio_supervisor.py`：`local` 为进程内子进程（默认）；`sidecar` 通过 HTTP 调用独立 sidecar 服务（`MCP_SIDECAR_URL`），约定 `POST /servers` 拉起、`DELETE /servers/{id}` 回收，由 `MCP_STDIO_MODE` 切换。连接层 `server_conn.py` 在 sidecar 模式下不拉起本地子进程，而是用 sidecar 返回的远程 endpoint 经 SSE 接入；sidecar 侧需把 stdio 能力桥接为 SSE/HTTP 端点。
- 健康检查与自动重启：后台协程按 `HEALTH_CHECK_INTERVAL` 周期 `ping` 各连接，失败后经 supervisor 重新拉起并重建连接；单连接重启次数达 `HEALTH_CHECK_MAX_RESTART` 后置为 `error`。开关与阈值见 `HEALTH_CHECK_ENABLED / HEALTH_CHECK_INTERVAL / HEALTH_CHECK_MAX_RESTART`。

## 七、主要 API

| 方法 | 路径 | 说明 |
| ---- | ---- | ---- |
| GET  | `/health/live` | 存活探针 |
| GET  | `/health/ready` | 就绪探针（DB/Redis/Qdrant） |
| GET  | `/api/auth/config` | OIDC 启用状态与客户端信息 |
| GET  | `/api/auth/login` | 跳转 IdP 授权 |
| GET  | `/api/auth/callback` | 回调换 token，签发内部 JWT |
| GET  | `/api/auth/me` | 当前登录用户 |
| POST | `/api/auth/logout` | 吊销当前会话 |
| POST | `/api/mcp-servers` | 注册并连接 MCP Server |
| GET  | `/api/mcp-servers` | MCP 服务列表（按租户） |
| GET  | `/api/mcp-servers/{id}/tools` | 拉取单服务工具列表 |
| POST | `/api/tasks/run` | 新建/恢复任务，SSE 流式返回（支持 `X-User-Id` / `Authorization` / `X-Tenant-Id`） |
| GET  | `/api/tasks/{task_id}/resume` | 读取任务快照 |
| GET  | `/api/audit/logs` | 审计日志（参数已脱敏，含 degraded 状态） |
| GET  | `/api/rbac/users` | 用户列表（按租户） |
| POST | `/api/rbac/users` | 新增用户（同租户唯一） |
| GET  | `/api/rbac/roles` | 角色列表（启动自动播种默认角色） |
| POST | `/api/rbac/users/{username}/roles` | 为用户绑定角色 |
| GET  | `/api/rbac/grants` | 工具授权列表（按租户） |
| POST | `/api/rbac/grants` | 新增角色工具授权 |
| GET  | `/api/usage/records` | 用量明细（按租户） |
| GET  | `/api/usage/summary?group_by=day\|user\|tool` | 成本与用量聚合（按租户） |
| GET  | `/api/usage/quota` | 当日配额用量与余量（按租户） |
| GET  | `/api/quota/overrides` | 当前租户配额覆盖记录 |
| PUT  | `/api/quota/overrides` |  upsert 当前租户配额覆盖（空值=继承全局） |
| DELETE | `/api/quota/overrides/{tenant_id}` | 删除租户覆盖，回退全局默认 |
| GET  | `/api/workflows` | 工作流模板列表（按租户） |
| POST | `/api/workflows` | 保存模板 |
| POST | `/api/workflows/run` | 按 DAG 解释器执行模板，SSE 下发节点事件 |
| GET/PUT/DELETE | `/api/workflows/{id}` | 读取 / 更新 / 删除模板 |
| POST | `/api/workflows/{id}/publish` | 发布模板，body 可带 `gray_percent`（0-100） |
| POST | `/api/workflows/{id}/archive` | 归档模板，清空灰度比例 |
| POST | `/api/workflows/{id}/clone-version` | 基于当前定义克隆为新版本草稿 |
| GET  | `/api/monitoring/metrics` | 工具调用 SLA 指标（按租户） |
| GET  | `/api/monitoring/alerts` | 告警记录（可筛未确认） |
| POST | `/api/monitoring/alerts/{id}/ack` | 确认告警 |
| GET  | `/api/enterprise/features` | 开源版/企业版能力开关与闭源扩展加载状态 |
| GET  | `/api/plugins` | 已注册校验器与成本策略只读清单 |

## 八、已实现能力

- **MCP Gateway**：stdio / sse 双传输；连接生命周期管理（异常释放、防子进程泄漏）；工具列表拉取
- **ToolProxy**：工具转发、服务白名单 + RBAC 校验、超时控制、失败重试、降级返回、审计落库、敏感参数脱敏
- **Agent Runtime**：LangGraph 标准工具闭环循环；每步 Redis 快照 + task_id 断点恢复；Qdrant 长期记忆召回与写入
- **重试/降级**：瞬时故障按指数退避重试；权限/参数类错误不重试；重试耗尽返回降级消息交回 LLM，不中断图执行
- **RBAC**：用户 → 角色 → 工具授权；admin 全放行；授权可按服务限定；未配置授权时兼容放行
- **成本计量**：自动记录 LLM tokens 与成本；支持按天/用户/工具聚合；十进制计价避免浮点误差
- **配额限流**：租户级每分钟限流与每日调用/Token 配额，超限 429，配额余量可查
- **DAG 引擎**：画布模板可解释执行，支持 start/llm/tool/condition/subgraph/loop 节点、条件分支、同层并行 fan-out（含 join 汇聚）、嵌套子图与受限循环
- **SLA 监控**：工具耗时/成功率/超时指标落库，失败与慢调用生成告警，支持确认闭环
- **后端加固**：全局异常捕获、CORS、SSE 错误事件下发、Pydantic 入参校验
- **前端**：MCP 注册表单 / 列表 / 工具查看、SSE 调试对话（带用户身份）、工作流画布（含试运行）、RBAC 管理、成本报表（含配额）、审计日志、SLA 监控页、插件体系观测页、企业版能力状态页、租户切换与 SSO 入口、统一导航

## 九、Phase 3：生态与商业化准备

### 9.1 可插拔插件体系

插件层位于 `agent_runtime/plugins.py`，提供两类可注册扩展点，内置校验器与默认计价策略通过同一链路接入：

**自定义工具校验器**：在工具调用前按注册顺序执行；任一校验器抛 `PermissionError` / `ValueError` 即拒绝调用。内置白名单与 RBAC 校验组装为链首，企业/租户可挂载参数脱敏、来源限制、合规审计等自定义规则。

**自定义成本策略**：计价策略可替换；默认策略按全局输入/输出单价计算。企业版可注册分级定价、按工具加价、包月抵扣等策略并设为默认。

```python
from slm_mcp_flow.agent_runtime.plugins import (
    ValidationContext, register_validator, register_cost_strategy,
)

# 自定义校验器：限制仅允许查询类工具
class ReadOnlyValidator:
    name = "read-only"

    def validate(self, ctx: ValidationContext) -> None:
        if ctx.tool_name.startswith("write_"):
            raise PermissionError(f"非只读工具 {ctx.tool_name} 被拦截")

register_validator(ReadOnlyValidator())

# 自定义成本策略：示例固定平摊计价
class FlatStrategy:
    name = "flat"

    def calc(self, prompt_tokens, completion_tokens, context=None):
        return "0.500000"

register_cost_strategy(FlatStrategy(), default=True)
```

已注册项可经 `GET /api/plugins` 只读观测（校验器清单、成本策略清单与默认策略），前端「插件体系」页据此展示；插件为进程内代码级扩展，不提供在线动态写入。

### 9.2 开源版 / 企业版能力矩阵

企业版增值包为闭源交付，开源仓库仅保留社区版基础能力；下列开关（`ENTERPRISE_*`，见 `config.py`）为企业版模块的配置占位，置 `True` 时由闭源增值包读取。

| 能力域 | 开源版（社区） | 企业版增值包（闭源） |
| ---- | ---- | ---- |
| SLA | 慢调用 / 失败指标落库与聚合告警 | 企业级 SLA 协议、保障等级与定制响应时效 |
| 高可用集群 | 就绪探针、Redis 外置会话/快照、sidecar 水平扩展预留 | 多副本调度、故障转移、状态复制与集群运维工具 |
| 外部 SSO | 标准 OIDC 单点登录、JWKS 签名/iss/aud/exp 验签 | 多 IdP 接入、SCIM 账号生命周期、群组/角色映射 |
| 技术支持 | 社区 issue 与文档 | 专属技术支持、SLA 响应、版本补丁与升级兼容承诺 |
| 插件扩展 | 校验器链、成本策略注册表（开源可插拔） | 企业私有校验/策略托管、统一升级与兼容承诺 |

> 专属技术支持为商业授权项，不包含在开源代码内；`ENTERPRISE_SUPPORT_PLAN` 仅记录授权档位。

**企业版加载骨架**（`agent_runtime/enterprise.py`）：把 `ENTERPRISE_*` 开关映射为能力清单；约定闭源扩展包名 `slm_mcp_flow_enterprise`，开启企业版后尝试导入，缺失或初始化异常时静默回退社区版、不阻断启动。`GET /api/enterprise/features` 返回当前版本（community/enterprise）、各能力开关与闭源包是否已加载。开源侧只保留探测与兜底，商业增强实现随闭源包交付。闭源包对接的开关契约、加载兜底行为与钩子注册点见 [`docs/enterprise-extension-contract.md`](docs/enterprise-extension-contract.md)。

### 9.3 POC 公开案例

面向 2–3 家企业的免费 POC，统一按 `docs/case-study-template.md` 结构沉淀公开案例文档（背景与痛点、方案接入、量化指标、结论与可复用经验）。

## 十、后续候选

已落地：滑动窗口限流、stdio sidecar 远程 HTTP 监管与 SSE 连接对接、外部 id_token JWKS 严格验签、DAG 同层并行 fan-out 与 join 汇聚、子图/循环节点、MCP 连接健康检查与自动重启、画布节点配置面板与子图/循环嵌套编辑器、连续失败聚合告警（Redis 跨副本共享）、loop 迭代次数暴露与输出变量回写、租户级配额覆盖配置表、工作流版本与灰度发布、插件体系（校验器链 / 成本策略注册表）。

后续候选：多灰度版本比例叠加的正交分桶、模板变更审计与回滚记录。
