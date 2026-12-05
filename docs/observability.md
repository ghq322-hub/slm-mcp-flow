# 日志与追踪

> 版本 0.3.0｜适用于开源版（社区版）

## 1. 一次请求的可追踪字段

后端所有日志都是 JSON（`structlog` 输出），一次请求内自动携带：

| 字段 | 来源 | 说明 |
| ---- | ---- | ---- |
| `request_id` | 中间件生成，或复用入站 `X-Request-Id` | 32 位 hex；合法外部 ID（8–64 位 `[A-Za-z0-9._-]`）原样复用 |
| `tenant` | 请求头 `X-Tenant-Id`，缺省 `default` | 多租户隔离维度 |
| `task_id` | `POST /api/tasks/run` 的请求体 | Agent 任务串起来的关键字段 |
| `event` | 各调用点 | 如 `request_finished`、`mcp_server_started`、`mcp_server_restarted` |
| `duration_ms` | 中间件 / 探针 | 请求耗时，慢请求定位入口 |

## 2. 响应头

每个响应都带 `X-Request-Id`；前端/网关可以把它记到错误上报里，用户反馈问题时凭这个 ID 直接定位日志。
CORS 已 `expose_headers=["X-Request-Id"]`，浏览器端可读。

## 3. 典型用法

```bash
# 客户端主动传追踪 ID，便于和前端/网关串联
curl -H "X-Request-Id: web-20261205-abc123" -H "X-Tenant-Id: acme" \
     https://your-host/api/usage/quota -D -

# 服务端日志按追踪 ID 捞整条链路
docker logs slm-backend 2>&1 | grep '"request_id": "web-20261205-abc123"'

# 按租户看错误
docker logs slm-backend 2>&1 | grep '"level": "error"' | grep '"tenant": "acme"'
```

## 4. 实现位置

| 内容 | 文件 |
| ---- | ---- |
| 中间件、ID 生成与校验、contextvar 绑定 | `backend/src/slm_mcp_flow/utils/trace.py` |
| structlog 注入（`merge_contextvars`） | `backend/src/slm_mcp_flow/utils/logger.py` |
| 中间件注册与 CORS 暴露头 | `backend/src/slm_mcp_flow/main.py` |
| 任务级绑定 | `backend/src/slm_mcp_flow/api/tasks.py` |
| 单测 | `backend/tests/test_trace.py` |

## 5. 边界与注意事项

- 只做**请求级**追踪，不引入 OpenTelemetry/Jaeger 等分布式追踪后端；如需跨服务链路，把
  `X-Request-Id` 透传给下游即可（MCP 工具调用走的是本进程连接，天然在同一请求上下文里）。
- SSE 流式返回（`/api/tasks/run`、`/api/workflows/run`）的 `request_finished` 日志在**响应流结束**时
  才写出，长时间流式任务用 `task_id` 过滤更直观。
- 追踪 ID 不落库：审计日志表已有独立 `id` 与租户/用户字段，追踪 ID 仅用于日志侧关联，避免给热路径加写放大。