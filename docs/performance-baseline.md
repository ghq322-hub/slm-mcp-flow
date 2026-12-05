# 压测基线与容量说明

> 测量日期 2026-12-05｜版本 0.3.0｜状态：可复现基线（脚本随仓库提供）

## 1. 测量环境

| 项 | 值 |
| -- | -- |
| 后端 | `mcflow-backend:latest`（由当前源码 `docker build` 构建），uvicorn 单进程单 worker |
| 中间件 | PostgreSQL 16、Redis 7、Qdrant（同 docker 网络，与后端仅一跳内网通信） |
| 数据库 | 独立库 `slm_mcp_flow_perf`，已执行 `alembic upgrade head`，`usage_records` 为空表 |
| 压测客户端 | 同一台机器的容器内 httpx 异步客户端（与被测服务共享 CPU 与网卡） |
| 硬件 | 单机开发环境（Windows + WSL2 Docker），非生产规格 |

> 说明：客户端与被测服务同机，会互相抢 CPU。以下数字适合做**回归基线**（改动前后对比），
> 不宜直接当作生产容量承诺；生产容量需在同规格隔离环境中复测。

## 2. 复现方式

```bash
# 1) 起一个独立中间件+性能库，灌迁移（略，见 docs/production-deployment.md）
# 2) 启动被测实例
docker run -d --name mcflow-perf --network mcflow_default -p 18080:8080 \
  -e DATABASE_URL=postgresql+psycopg2://postgres:postgres@postgres:5432/slm_mcp_flow_perf \
  -e REDIS_URL=redis://redis:6379/1 -e QDRANT_URL=http://qdrant:6333 \
  mcflow-backend:latest

# 3) 压测
python scripts/load_test.py --base-url http://mcflow-perf:8080 --concurrency 20 --duration 15
```

`scripts/load_test.py` 为闭环并发压测（每 worker 串行发请求），输出请求数、RPS、错误率、
P50/P95/P99 与均值，不依赖 k6/Locust，离线环境可直接跑。

## 3. 基线结果

### 3.1 并发 10（轻载，观察单请求成本）

| 接口 | RPS | 错误率 | P50 | P95 | P99 |
| ---- | --- | ------ | --- | --- | --- |
| `GET /api/usage/quota` | 241.3 | 0.00% | 37.7 ms | 47.3 ms | 218.1 ms |
| `GET /api/usage/summary` | 285.5 | 0.00% | 34.6 ms | 46.9 ms | 54.3 ms |

### 3.2 并发 20（推荐工作点）

| 接口 | 请求数 | RPS | 错误率 | P50 | P95 | P99 |
| ---- | ------ | --- | ------ | --- | --- | --- |
| `GET /health/live` | 5049 | 335.8 | 0.00% | 37.5 ms | 179.4 ms | 273.4 ms |
| `GET /health/ready` | 4217 | 280.3 | 0.00% | 65.9 ms | 145.6 ms | 281.8 ms |
| `GET /api/mcp-servers/` | 4301 | 285.9 | 0.00% | 66.5 ms | 97.4 ms | 203.6 ms |
| `GET /api/usage/quota` | 3367 | 223.5 | 0.00% | 77.0 ms | 150.8 ms | 284.9 ms |
| `GET /api/usage/summary` | 4119 | 273.7 | 0.00% | 67.7 ms | 140.8 ms | 272.0 ms |

### 3.3 并发 50（过载，观察退化形态）

| 接口 | RPS | 错误率 | P50 | P95 | P99 |
| ---- | --- | ------ | --- | --- | --- |
| `GET /health/live` | 218.6 | 0.00% | 135.4 ms | 763.0 ms | 1354.1 ms |
| `GET /health/ready` | 101.3 | 0.00% | 367.7 ms | 1319.4 ms | 1942.4 ms |
| `GET /api/mcp-servers/` | 124.3 | 0.00% | 286.6 ms | 1122.1 ms | 1654.2 ms |
| `GET /api/usage/quota` | 105.9 | 0.00% | 321.8 ms | 1323.0 ms | 1700.5 ms |
| `GET /api/usage/summary` | 104.0 | 0.00% | 325.9 ms | 1358.3 ms | 1971.1 ms |

## 4. 结论

- **单实例吞吐天花板约 300 RPS（读接口）**，出现在并发 20 附近；并发 50 时吞吐回落到
  100–220 RPS、P95 升到 0.7–1.4 s，属于单 worker 饱和后的正常排队，**未出现错误**。
- 事件循环本身不是瓶颈来源（`/health/live` 在过载下仍有 218 RPS），瓶颈在
  DB 会话与请求级线程池。**扩容优先加 worker/副本，而不是加并发**。
- 容量建议：单 worker 规划 100 RPS 稳态（P95 预期 < 150 ms）；需要更高吞吐时用
  `uvicorn --workers N` 或多副本水平扩展，并按 `DB_POOL_SIZE × worker 数 ≤ PG max_connections`
  调 `DB_POOL_SIZE`（默认 10，`DB_MAX_OVERFLOW` 默认 20）。

## 5. 本轮压测暴露并修复的缺陷

压测不是走过场——第一轮并发 50 直接把实例打挂（`/health/live` 也超时），排查出两个真问题：

### 5.1 `async` 路由里跑同步 SQLAlchemy 查询（已修）

`agent_runtime/quota.py` 的 `resolve_limits()` 是同步 DB 查询，但被 `async def get_quota()` /
`async def check_and_consume()` 直接调用。并发上来后慢查询占住事件循环，整个进程（含健康检查）
一起卡死，连接池 30 条连接全部卡在 `idle in transaction`。

修复：新增 `_resolve_limits()`，把同步查询丢进**独立线程池**（`ThreadPoolExecutor(8)`）执行。

> 为什么不用 `starlette.concurrency.run_in_threadpool`（anyio 默认线程池）：FastAPI 的同步
> 依赖（`get_db`）在整个请求生命周期占住该池令牌，`async` 处理函数在高并发下再申请同一池的令牌
> 会**自锁**——实测并发 50、池大小 40 时必然死锁。用独立线程池与请求级线程池解耦。

回归测试：`backend/tests/test_quota_concurrency.py`（8 路并发 + 假慢 Session，断言总耗时 < 1.0s，
即断言「没有在事件循环里串行」）。

### 5.2 本地镜像陈旧，掩盖了代码改动（已修）

第一次修复后现象不变，抓 `faulthandler` 栈才看清：容器实际加载的是
`/usr/local/lib/python3.11/site-packages/mcflow/...`——镜像 `CMD` 为旧版 `uvicorn mcflow.main:app`，
而仓库 `Dockerfile` 早已是 `slm_mcp_flow.main:app`。即本地 `mcflow-backend:latest` 是更早源码构建的残留。

处理：用当前源码重新 `docker build` 后再测。**教训**：压测/演练前先确认镜像是当前源码构建的，
否则测的是旧版本；验证方法 `docker exec <c> python -c "import slm_mcp_flow; print(slm_mcp_flow.__file__)"`
或直接在启动日志里核对模块名。

## 6. 未覆盖

- 写接口（`POST /api/tasks/run`、`POST /api/workflows/run`）与 SSE 长连接的并发行为：需要真实
  模型后端，放在手工 E2E 记录里单独测（见 `docs/e2e-manual-verification.md`）。
- 多副本/多 worker 下的横向扩展曲线：单机环境不具备条件，生产环境需补测。