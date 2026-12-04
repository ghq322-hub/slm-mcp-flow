# 集成测试说明

## 分层与运行

后端测试按 `unit` / `integration` 两个 marker 划分（见 `backend/pyproject.toml`）：

- `pytest`（默认，等价 `-m 'not integration'`）：只跑单元/桩层用例，不依赖外部中间件。
- `pytest -m integration`：跑集成用例，按环境自动选择真实中间件或回退。

```bash
cd backend
pytest -q                      # 单元（默认）
pytest -m integration -q       # 集成
pytest -q -m "integration or not integration"   # 全量
```

## 夹具行为（`conftest.py`）

| 夹具 | 有环境变量 | 无环境变量 |
| ---- | ---------- | ---------- |
| `db_session` | 提供 `TEST_DATABASE_URL` 时连真实 PostgreSQL；表结构由 Alembic 迁移建好，每个用例前清空全部业务表 | 回退 SQLite 内存库，`create_all` 建表，用例后 `drop_all` |
| `redis_client` | 提供 `TEST_REDIS_URL` 时连真实 Redis，用例结束清理 `slm_mcp_flow:*` 键 | `pytest.skip`（依赖 Redis 的用例跳过，不误判失败） |

约定：

- 数据库必须先迁移：`alembic upgrade head`（夹具不清库结构，只清数据）。
- 建议使用独立测试库（如 `slm_mcp_flow_test`），避免清空业务数据。
- 异步用例由 `pytest-asyncio` 以 `asyncio_mode=auto` 驱动，事件循环为 session 级（`pyproject.toml` 中 `asyncio_default_test_loop_scope`），保证全局 Redis 客户端不跨循环复用。
- 连接串需显式指定 psycopg2 方言：`postgresql+psycopg2://...`（SQLAlchemy 否则会尝试 psycopg3 并报 `ModuleNotFoundError: psycopg`）。

## 已落地的集成用例（真实 PG / Redis）

| 文件 | 覆盖 |
| ---- | ---- |
| `test_tenant_isolation.py` | 跨租户隔离：MCP 服务、审计、用量、RBAC 授权、工作流模板 A/B 互不可见 |
| `test_pg_audit.py` | 审计落库与脱敏：敏感键置 `***redacted***`、手机号与错误回传 PII 掩码、按租户回读 |
| `test_pg_workflow.py` | 工作流生命周期：草稿 → 发布（灰度百分比/发布时间落库）→ 归档；版本号按租户+名称递增；租户隔离 |
| `test_redis_snapshot.py` | 任务快照：写入还原、按 `task_id` 复用历史消息并追加新提问、重置 `tool_loop_count`、未命中返回 `None` |
| `test_redis_quota.py` | 配额与限流：每日调用耗尽 429、60s 滑动窗口超限 429、配额余量按已用量计算 |

当前实测：单元 60 + 集成 17 = **77 passed**（PostgreSQL 16 / Redis 7）。

## 未纳入自动化（需手工端到端验证）

以下链路依赖外部模型/工具端点，不进自动化断言：

1. 完整 LLM 对话与工具调用循环（需 OpenAI 兼容模型端点）。
2. 真实 MCP 工具进程调用与工具发现问题（需可用的 stdio/SSE MCP 服务）。
3. 任务运行 SSE 事件闭环（`node_start / node_end / done / error` 下发）。
4. Qdrant 嵌入记忆检索（需嵌入模型）。

手工验证步骤见根目录 `README.md` 的演示流程（注册 filesystem MCP → 调试对话 → 观察 SSE）。

## 在容器内跑（本机 Docker 环境）

后端镜像 `mcflow-backend:latest` 未预装 pytest，运行时临时安装；容器需加入中间件网络并注入连接串：

```bash
docker run --rm --network mcflow_default \
  -e DATABASE_URL=postgresql+psycopg2://postgres:postgres@postgres:5432/slm_mcp_flow_test \
  -e TEST_DATABASE_URL=postgresql+psycopg2://postgres:postgres@postgres:5432/slm_mcp_flow_test \
  -e REDIS_URL=redis://redis:6379/0 \
  -e TEST_REDIS_URL=redis://redis:6379/0 \
  -e QDRANT_URL=http://qdrant:6333 \
  -e PYTHONPATH=/repo/backend/src \
  -v <repo>:/repo -w /repo/backend \
  mcflow-backend:latest sh -c 'pip install -q pytest pytest-asyncio; pytest -m integration -q'
```

## CI

`.github/workflows/ci.yml` 的 `backend-integration` job 以 `postgres:16` / `redis:7-alpine` / `qdrant` 为 services，
依次执行 `alembic upgrade head` 与 `pytest -m integration -q`，环境变量同上（连接串指向 `postgres` / `redis` 服务名）。