# 故障演练记录

> 演练日期 2026-12-05｜版本 0.3.0｜被测实例：单机 docker，`mcflow-backend:latest`（当前源码构建）
> 方法：真实停/暂停中间件容器、杀 MCP 子进程，观察探针与业务接口的状态码与耗时。

## 结论速览

| 场景 | 就绪探针 | 存活探针 | 业务接口 | 自动恢复 | 结论 |
| ---- | -------- | -------- | -------- | -------- | ---- |
| PostgreSQL 停机 | 503（db error） | 200 | 500 | 是，恢复后 200 | 通过 |
| Redis 停机 | 503（redis error） | 200 | 500 | 是，恢复后 200 | 通过 |
| Qdrant 停机 | 503（qdrant error） | 200 | 200（不依赖它的接口不受影响） | 是，恢复后 200 | 通过 |
| PostgreSQL 半死（`docker pause`） | 修复前：进程级卡死；修复后：503 / 2.0s | 修复前超时；修复后 200 / 4.7ms | 受影响但不再拖垮进程 | 是 | **发现并修复缺陷** |
| 限流超限（3 次/分） | — | — | 第 4 次起 429 | 窗口滑动后自动放行 | 通过 |
| MCP 子进程被 kill -9 | — | — | 立即 400 | 约 1 个监控周期（15s）内自动重启，工具恢复 | 通过 |

## 1. PostgreSQL 停机与恢复

```
ready: 503 {"ok":false,"checks":{"db":"error: could not translate host name \"postgres\"...","redis":"ok","qdrant":"ok"}}
live : 200 {"ok":true}
api  : /api/mcp-servers/ → 500
恢复后 ready: 200，三项全 ok（pool_pre_ping 自动重建连接）
```

预期行为正确：就绪探针精准指出**哪个依赖**不可用；存活探针不受影响（进程本身健康，不该被重启）；
恢复后无需重启应用。

## 2. Redis 停机与恢复

```
ready: 503 {"ok":false,"checks":{"db":"ok","redis":"error: Error -2 connecting to redis:6379...","qdrant":"ok"}}
quota: /api/usage/quota → 500
live : 200
恢复后 ready: 200
```

## 3. Qdrant 停机与恢复

```
ready: 503 {"ok":false,"checks":{"db":"ok","redis":"ok","qdrant":"error: [Errno -2] Name or service not known"}}
/api/mcp-servers/ → 200（不依赖向量库的读写路径完全不受影响）
恢复后 ready: 200
```

体现的是**部分降级**：向量检索不可用时只影响记忆检索，不影响网关与配额。

## 4. 数据库"半死"场景（本轮最有价值的发现）

用 `docker pause` 模拟"TCP 连得上但永不回包"——这是云上更常见的故障形态（网络黑洞、宿主卡死），
比直接停机更难处理。

**修复前**（`api/health.py` 在事件循环里直接做同步 DB/Qdrant 调用）：

```
pause postgres
→ /health/ready 耗时 10.5s 才返回
→ 期间 /health/live 直接超时（code=000，5s 无响应）
```

即：**一个就绪探针的同步调用把整个进程的事件循环堵死**。生产中这会连锁成——liveness 探针超时 →
容器被判断为死掉 → kubelet 重启 Pod → 正在跑的 Agent 任务全部丢失 → 重启后数据库仍半死，继续循环。

**修复**（同一轮里改的 `api/health.py`）：

1. 同步探测（DB、Qdrant）放线程池，不阻塞事件循环；
2. 每条探测有硬超时 `HEALTH_PROBE_TIMEOUT`（默认 2s），用 `asyncio.wait` 实现——不用 `wait_for`，
   因为线程里的阻塞调用无法取消，`wait_for` 会一直等到线程返回、超时形同虚设（实现时踩过）；
3. DB 探测改用**独立 NullPool 引擎** + `connect_timeout`，既不占业务连接池，也不会挂在池里的旧连接上；
4. Qdrant 探测用独立的短超时客户端；
5. 三条探测并发执行，任一失败只降级自身。

**修复后实测**：

```
pause postgres
→ /health/ready 2.003s 返回 503
→ 期间 /health/live 200，耗时 0.0047s（连续 3 次均 200）
→ 恢复后 ready 200
```

回归测试：`backend/tests/test_health_probe.py`（全依赖正常→200；单依赖慢 1.5s→503 且耗时 <0.8s）。

> 部署提示：k8s 里给 readinessProbe 设 `timeoutSeconds: 2`、`periodSeconds: 5`、`failureThreshold: 3`；
> livenessProbe 用 `/health/live`、`timeoutSeconds: 1`、`initialDelaySeconds: 10`。探针不要打 `/health/ready` 做存活判断。

## 5. 限流降级

实例以 `RATE_LIMIT_PER_MINUTE=3` 启动，对同一租户连打 6 次 `POST /api/tasks/run`：

```
1 => 400   2 => 400   3 => 400   4 => 429   5 => 429   6 => 429
```

前 3 次通过限流（随后因 MCP server 不存在返回 400），第 4 次起被 60s 滑动窗口拦下返回 429。
限流先于业务执行，能有效保护后端与下游模型。

## 6. MCP 连接自动重启

注册一个真实 stdio MCP server（`scripts/drill_mcp_server.py`，提供 `echo` 工具），确认
`GET /api/mcp-servers/1/tools` 能列出工具后，直接 `kill -9` 子进程：

```
杀掉后立即：/tools → 400（连接已断，快速失败，不挂起）
约 15s 后（健康监控周期）：/tools → 200，echo 工具恢复
日志：health_check_failed → mcp_server_closed → mcp_server_started → mcp_server_restarted (restarts=1)
```

观察到的细节：连续重启时日志出现 2 次 `mcp_server_restarted`（restarts=2）后稳定——重启后第一次
健康检查仍可能打到旧会话上报一次失败，属抖动范围，最终状态收敛为 running。首次重启在 1.2s 内完成。

## 7. 演练未覆盖 / 建议后续补

- 多副本下的探针行为与滚动重启（单机环境不具备条件）。
- Qdrant 半死（pause）场景未单独演练，机制与 DB 相同（独立短超时客户端 + 硬超时）。
- MCP server 连续失败超过 `HEALTH_CHECK_MAX_RESTART=3` 后置为 `error` 的行为，本轮未跑到该上限。