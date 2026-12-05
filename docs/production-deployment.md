# 生产部署手册（社区版）

> 适用范围：slm-mcp-flow 社区版（Apache-2.0）自托管部署。本手册覆盖单副本生产部署、备份恢复与升级回滚；
> 多副本调度、故障转移、状态复制、多 IdP/SCIM、企业 SLA 与专属支持属闭源企业版能力，不在本手册承诺范围内。
>
> 口径：社区版可用于内部试点与受控生产环境，但不提供生产 SLA 与专属技术支持；上线前请按本手册逐项核对。

## 1. 拓扑与组件

| 组件 | 角色 | 默认端口 | 生产暴露要求 |
| ---- | ---- | -------- | ------------ |
| backend | FastAPI 后端（Agent 编排 / MCP 网关 / API） | 8080 | 经反向代理/网关暴露，强制 HTTPS |
| frontend | React 控制台静态资源 | 5173 | 由反向代理托管，或构建后交由静态服务器/CDN |
| PostgreSQL 16 | 业务数据：MCP 服务、审计、用量、RBAC、工作流、配额 | 5432 | **不对外发布**，仅后端内网可达 |
| Redis 7 | 任务快照、OIDC state、登录会话、配额/限流计数、告警状态 | 6379 | **不对外发布**，仅后端内网可达 |
| Qdrant | 长期记忆向量库 | 6333 | **不对外发布**，仅后端内网可达 |
| 模型端点 | OpenAI 兼容 LLM 与嵌入服务（外部或内网 vLLM/Qwen/Ollama 等） | — | 由后端出站访问，密钥经密钥管理注入 |

数据面依赖（PG/Redis/Qdrant）与后端应处于同一内网；前端浏览器只与后端 API（经代理）通信。

## 2. 部署前准备

1. 获取代码：克隆公开仓库，确认版本标签与 `CHANGELOG.md` 一致。
2. 运行环境：
   - 后端：Python 3.11（生产镜像基于 `python:3.11-slim`）；
   - 前端：Node 22（构建阶段）；
   - 容器化部署：Docker + Docker Compose。
3. 生成必需密钥（在安全环境执行，勿提交仓库）：
   ```bash
   openssl rand -hex 32   # JWT_SECRET
   ```
4. 准备数据库：独立 PG 实例与业务库、强口令最小权限账号；Redis 与 Qdrant 实例建议开启持久化（见第 6 节）。

## 3. 配置清单（上线必改）

复制 `.env.example` 为 `backend/.env`，按下表逐项设置。`APP_ENV=production` 时，后端启动会校验下列安全项，任一不满足将阻断启动。

| 配置项 | 生产要求 | 说明 |
| ------ | -------- | ---- |
| `APP_ENV` | `production` | 开启生产安全校验；开发默认值仅在 `development` 告警放行 |
| `JWT_SECRET` | 替换为 `openssl rand -hex 32` 输出的随机长串 | 保留 `dev-insecure-change-me` 将被阻断；用于内部会话 JWT 签名 |
| `ANONYMOUS_ALLOWED` | `false` | 关闭匿名访问，强制走 OIDC 登录 |
| `OIDC_ENABLED` | `true` | 生产必须启用标准 OIDC 单点登录 |
| `OIDC_VERIFY_SIGNATURE` | `true` | 保持 id_token 签名与 iss/aud/exp 验签开启，禁止生产关闭 |
| `OIDC_DISCOVERY_URL` / `OIDC_CLIENT_ID` / `OIDC_CLIENT_SECRET` / `OIDC_REDIRECT_URI` | 按 IdP 实际填写 | redirect_uri 需与 IdP 登记一致 |
| `CORS_ORIGINS` | 只列实际前端来源域名，禁止 `*` | 开启凭证后不允许通配源 |
| `DATABASE_URL` | 指向内网 PG，强口令账号 | 方言为 `postgresql+psycopg2://` |
| `REDIS_URL` / `QDRANT_URL` | 指向内网实例 | 仅后端可达 |
| `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `MODEL_NAME` | 指向受控模型网关；密钥不入仓库 | 嵌入模型与 `EMBEDDING_MODEL` / `EMBEDDING_DIM` 需对齐 |
| `QUOTA_DAILY_CALLS` / `QUOTA_DAILY_TOKENS` / `RATE_LIMIT_PER_MINUTE` | 按租户容量设置，不要保留 `-1`（不限） | 限流为 60s 滑动窗口；租户级覆盖见 `tenant_quotas` 表 |
| `LOG_LEVEL` | 生产建议 `INFO` 或 `WARNING` | 避免把密钥、请求体等敏感信息写入日志 |

> 其余连接池、超时、重试、SLA 阈值、健康检查参数保留默认或按容量调整；含义见 `.env.example` 注释。

## 4. 安装与启动

### 4.1 容器化（推荐）

```bash
# 1. 准备 backend/.env（见第 3 节）
# 2. 构建并启动
docker compose up --build -d

# 3. 执行数据库迁移（生产以 Alembic 为准）
docker compose exec backend alembic upgrade head
```

启动后校验：
- 存活探针：`GET /health/live` → 200；
- 就绪探针：`GET /health/ready` → 200（检查 PG/Redis/Qdrant 连通，依赖不可用返回 503）；
- 浏览器打开前端来源域名，经 OIDC 登录进入控制台。

### 4.2 源码部署（不用 Compose）

后端：
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
# 生产安装使用锁定依赖树（Linux/Python 3.11）
pip install -r requirements-lock.txt
alembic upgrade head
uvicorn slm_mcp_flow.main:app --host 0.0.0.0 --port 8080
```

前端：
```bash
cd frontend
npm ci
npm run build   # 产物交静态服务器/CDN 托管
```

### 4.3 依赖锁定说明

`backend/requirements-lock.txt` 由 `pip-compile` 在 Linux/Python 3.11 环境生成，锁定全部直接与传递依赖版本。
**不要在 Windows 本地重新生成后提交**：`pywin32` 等 `sys_platform=='win32'` 专属依赖会被无条件锁入，导致 Linux 镜像构建失败。
更新依赖时，在 Linux/CI 环境执行 `pip-compile pyproject.toml -o requirements-lock.txt` 后复核锁文件。

## 5. 上线校验清单

- [ ] `/health/live` 与 `/health/ready` 均 200；
- [ ] OIDC 登录成功，失败/成功均落 `oidc_login` 审计；
- [ ] 注册一个 MCP 服务并拉取工具列表，发起一轮工具调用，审计日志可见 `mcp_tool_call` 记录且敏感参数已脱敏；
- [ ] 未授权工具在审计中标记 `degraded`，返回降级消息且不中断会话；
- [ ] 配额超限场景返回 429；配额余量接口 `GET /api/usage/quota` 数值正确；
- [ ] PG/Redis/Qdrant 端口未在公网监听；
- [ ] 反向代理启用 HTTPS，Cookie 具备 `Secure`/`HttpOnly`/`SameSite` 属性，安全响应头已下发。

## 6. 备份与恢复

### 6.1 PostgreSQL

备份（定时 `pg_dump`）：
```bash
pg_dump -h <pg-host> -U <user> -d slm_mcp_flow -F c -f slm_mcp_flow_$(date +%F).dump
```

恢复（在新库上）：
```bash
createdb -h <pg-host> -U <user> slm_mcp_flow_restore
pg_restore -h <pg-host> -U <user> -d slm_mcp_flow_restore slm_mcp_flow_YYYY-MM-DD.dump
```
恢复后用 `alembic current` 核对迁移版本，必要时 `alembic upgrade head`。

### 6.2 Redis

快照/会话/限流计数属可重建的运行态数据：丢失后会话需重新登录、在途任务需凭 `task_id` 恢复快照、限流计数窗口重置。
如需持久化，在 Redis 配置开启 RDB 快照（或 AOF），并备份持久化目录；恢复后校验 `/health/ready`。

### 6.3 Qdrant

长期记忆向量库：备份 `/qdrant/storage` 数据目录（或使用 Qdrant 快照接口）。恢复后核对集合维度与 `EMBEDDING_DIM` 一致。

### 6.4 备份策略建议

- PG：每日全量 `pg_dump`，保留近 7–30 天；审计与用量记录按合规留存周期调整；
- Redis/Qdrant：按记忆与会话重要性制定快照频率；
- 定期做一次恢复演练，确认备份可用。

## 7. 升级与回滚

### 7.1 升级

1. 在变更窗口内停止写入或切流到备用实例；
2. 拉取目标版本标签，复核 `CHANGELOG.md` 的 Breaking/迁移说明；
3. 后端按锁定文件重装依赖，执行 `alembic upgrade head`；
4. 滚动重启后端实例，逐个通过 `/health/ready` 后再接流；
5. 前端重新构建发布静态产物。

### 7.2 回滚

- **应用层**：回退到上一版本镜像/源码，重装对应锁定依赖后重启；
- **数据库**：Alembic 迁移以向前兼容为原则；回滚前先确认目标版本与当前 schema 兼容，必要时用 `alembic downgrade -1` 或从备份恢复。禁止在生产手改已上线表结构；
- **前端**：静态产物可快速回退上一版本构建。

> 升级前务必备份 PG；涉及表结构变更时，先在预发环境验证升级与回滚路径。

## 8. 多副本前置条件与边界

已具备的跨实例共享基础：
- 任务快照、OIDC state、登录会话落在 Redis；长期记忆落在 Qdrant；会话/快照可跨实例读取；
- 就绪探针分别检查 PG/Redis/Qdrant；数据库连接池参数外置并开启 `pool_pre_ping`。

部署多副本时的注意事项：
- **stdio 类型 MCP**：`local` 模式子进程是实例内本地状态，多副本需粘性会话，或改用 `sidecar` 模式把子进程管理委托给独立 sidecar 服务；
- 负载均衡需做会话粘性（或确保无状态请求可任意路由）；
- 集群调度、故障转移、跨副本状态复制与集群运维工具属闭源企业版能力，开源版不提供相关保障。

## 9. 运维与观测

- 健康检查：后端按 `HEALTH_CHECK_INTERVAL` 周期探测 MCP 连接，失败后按 `HEALTH_CHECK_MAX_RESTART` 自动重启；达上限置为 `error`；
- 指标与告警：工具耗时/成功率/状态落 `tool_metrics`，慢调用与连续失败聚合告警落 `alert_records`；接口见 `GET /api/monitoring/metrics`、`GET /api/monitoring/alerts`；
- 日志：结构化日志经 `structlog` 输出；每条请求日志带 `request_id` / `tenant`，任务入口带 `task_id`，
  响应头回写 `X-Request-Id`，排查单次请求可按追踪 ID 串联（详见 `docs/observability.md`）；
- 依赖安全：发版前复跑 `pip-audit` 与 `npm audit --omit=dev`，高危/严重项清零或记录显式豁免。

## 10. 不在开源版范围

以下能力仅在闭源企业版交付，开源仓库中的 `ENTERPRISE_*` 开关与探测骨架不构成生产能力承诺：
- 多副本调度、故障转移、状态复制与集群运维工具；
- 多 IdP 接入、SCIM 账号生命周期、群组→角色映射；
- 企业级 SLA 保障等级、赔付规则与专属技术支持。

对接契约见 [`enterprise-extension-contract.md`](enterprise-extension-contract.md)，商业化差距清单见 [`commercial-readiness.md`](commercial-readiness.md)。
