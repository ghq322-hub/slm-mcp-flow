# 集成测试说明

## 分层与运行

后端测试按 `unit` / `integration` 两个 marker 划分（见 `pyproject.toml`）：

- `pytest`（默认，等价 `-m 'not integration'`）：只跑单元/桩层用例，不依赖外部中间件。
- `pytest -m unit`：同上，显式指定。
- `pytest -m integration`：跑集成用例，需要数据库 / Redis / Qdrant 等外部服务。

## 已落地（本机可复现）

- `conftest.py` 提供 `db_session` 夹具：SQLite 内存库，建全量表结构，用于不依赖
  PostgreSQL 方言的数据层隔离 / 落库断言。
- `test_tenant_isolation.py`：跨租户数据隔离，覆盖 MCP 服务、审计日志、用量记录、
  RBAC 授权、工作流模板五类表；A 租户记录在 B 租户查询中不可见。

## 待 CI / 中间件环境补齐

本机沙箱无 Docker，以下真实链路用例在具备 PG/Redis/Qdrant 的 CI 环境补齐
（可复用根目录 `docker-compose.yml` 服务，或改用 testcontainers 会话级容器 + 清理）：

1. **注册 → 发现 → SSE 闭环**：注册 MCP 服务 → 工具发现 → 任务运行 SSE 事件流 →
   断言落库记录与推送事件。
2. **快照恢复**：任务快照写入 Redis，重启/重放后可从快照恢复上下文。
3. **RBAC 授权 / 降级**：未授权工具走降级路径（不抛 500，返回降级结构）；
   HTTP 层跨租户访问返回 403/404 且不泄露资源存在性。
4. **配额超限 429**：达到租户每日调用 / token / 每分钟上限时返回 429。
5. **工作流模板发布与试运行**：草稿 → 发布 → 试运行跑通 DAG。
6. **告警聚合**：同一工具连续失败达阈值后聚合为一条告警记录。

### 夹具与环境约定

- 数据库：`DATABASE_URL` 指向临时 PG；用例开始前 `alembic upgrade head` 建表，
  结束后清理 schema / 容器。
- Redis：`TEST_REDIS_URL`（夹具 `redis_available` 在未提供时 `skip`，不误判失败）；
  会话、快照、配额计数、限流窗口依赖该连接。
- Qdrant：`QDRANT_URL` 指向临时实例；嵌入检索相关用例依赖该连接。
- 鉴权：集成用例使用内部签发的测试会话 JWT，不触碰真实 OIDC IdP。
