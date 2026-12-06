# 更新记录（Changelog）

本项目遵循语义化版本（SemVer）：`MAJOR.MINOR.PATCH`。
每条记录按 **Added（新增）/ Changed（变更）/ Fixed（修复）** 分组；日期为发版日期。

## [Unreleased]

### Added
- **跨副本工具调用转发**（`mcp_gateway/forward.py` + `api/internal.py`，0.6.0，默认关闭）：0.4.0 只能
  返回 409 让调用方自己重试，而外部客户端通常拿不到副本内网地址，等于把内部拓扑暴露出去还解决不了
  问题。开启后网关内部把调用转给持有连接的副本，调用方无感：
  - `MCP_FORWARD_ENABLED=1` + `MCP_FORWARD_TOKEN`（共享串，**为空即视为未启用**——否则内部端点
    会变成免鉴权的任意工具执行入口）；
  - 内部端点 `POST /api/internal/mcp/forward` 只执行**本副本确实持有**的连接，不持有返回
    `409 mcp_server_not_local`，不做二次转发（防环）；`X-MCP-Forward-Hops` 超限返回
    `409 forward_hop_limit`；token 用 `compare_digest` 比对，不匹配 401；
  - `MCP_FORWARD_ALLOWED_HOSTS` 限定可转发主机；转发失败（网络/超时/对端 4xx-5xx）**回退 409**，
    记 `mcp_forward_failed` 带 reason，不把失败伪装成成功；
  - 鉴权在发起侧完成（白名单/RBAC 已过），内部不重复用户态鉴权，审计带 `user_id`/`request_id`。
  测试见 `backend/tests/test_mcp_forward.py`（16 例，含真 HTTP 对端与真 ASGI 端点）。
  - **列工具同样转发**（`op=list`）：任务执行必然先 `list_tools`，只转发 `call` 时带转发也会在
    列工具这一步 409，等于转发白开。内部端点按 `op` 分流，`tool_proxy.list_tools` 同样走转发，
    失败照旧回退 409。
- **多身份源扩展点**（`security/oidc.py`，0.5.0）：社区版只认一套 `OIDC_*` 配置，企业客户多个
  issuer 并存时无法同时完成授权码交换。新增 `OidcProvider`（id/issuer/client_id/secret/端点/
  `token_auth_method`/`extra_auth_params`）、`OidcProviderResolver` 协议与
  `register_oidc_provider_resolver()`；注册后 `/auth/login?idp=..|email=..`、
  `/auth/callback`、`/auth/config` 全部按 provider 执行（跳转、换 token、issuer+audience 验签，
  JWKS 按 `jwks_uri` 缓存）。**未注册时行为与之前完全一致**（`/auth/config` 多返回 `mode: single`）。
  state 记录里保存 `idp`，回调据此选择 token 端点——不能由回调参数决定，否则 A 的 code 可拿去
  B 的端点交换。`fill_provider_endpoints()` 按 issuer 拉 `.well-known` 并缓存，只补空字段，
  不覆盖显式配置（客户内网别名场景）。测试见 `backend/tests/test_oidc_multi_idp.py`（7 例，真
  HTTP 身份源 + 真 RSA 验签）。
- **连接路由钩子**（`mcp_gateway/routing.py`，0.4.0）：多副本部署时 MCP 连接只属于建立它的
  进程，请求被分到别的副本会得到 `MCP server not connected`——能看见失败，看不出原因。
  现在上层可 `register_connection_router()` 注册钩子：连接不在本副本时，工具代理先问归属，
  查到就抛 `McpServerOnOtherReplica`（携带持有者 endpoint），全局异常处理器返回
  `409 mcp_server_on_other_replica` + `X-MCP-Owner-Endpoint`。**社区版不注册钩子时行为与之前
  完全一致**；`McpManager` 同时新增 `local_server_ids()` / `has_local_connection()` 供上层上报。
  不做自动转发：转发涉及鉴权、超时、幂等与审计归属，属于网关层职责。
  测试见 `backend/tests/test_mcp_routing.py`（12 例）。
- **可复现交付产物**：`scripts/build_release.sh` 一键产出后端 wheel/sdist、离线依赖仓（82 wheels）
  与前端静态产物；`docs/release-manifest.md` 记录组件版本、锁文件 SHA-256 与离线部署步骤。
- **压测基线与容量说明**（`scripts/load_test.py`、`docs/performance-baseline.md`）：单 worker
  读接口约 300 RPS 饱和，并发 20 为推荐工作点；含容量规划与池大小建议。
- **请求追踪**（`utils/trace.py`、`docs/observability.md`）：中间件为每个请求生成/复用
  `X-Request-Id` 并回写响应头，`request_id`/`tenant`/`task_id` 注入 structlog 日志；
  CORS 暴露该响应头供前端串联。
- **一次性兑换码登录**：新增 `POST /api/auth/exchange`，OIDC 回调改用 60s 单次有效 code 换 token。
- 故障演练记录 `docs/fault-drill.md`：PG/Redis/Qdrant 停机与恢复、数据库半死、限流、MCP 自动重启。
- 手工端到端验证记录 `docs/e2e-manual-verification.md`：真实小模型 + 真实 stdio MCP 跑通
  对话—工具调用—记忆检索—落库闭环，含跨租户隔离、追踪 ID、断点恢复的实测输出。
- 启动时按数据库记录恢复已注册的 MCP Server 连接（`restore_servers_from_db`），
  修复重启后工具全部失联。

### Changed
- 文档：`docs/commercial-readiness.md` 按 2026-12-05 现状重写——社区版阶段 0–2 记为已达标，
  商业版差距收敛为「可收费能力 / 授权与交付 / 可追责」三层，并记录 HA 的架构前置约束；
  `docs/production-readiness-plan.md` 的现状数字与完成状态同步对齐。
- `/health/ready` 重写：同步 DB/Qdrant 探测移出事件循环，每条依赖 2s 硬超时
  （新增 `HEALTH_PROBE_TIMEOUT`），DB 探测用独立 NullPool 引擎，不再占用业务连接池。
- 登录回调不再把会话 token 拼进跳转 URL（避免进入浏览器历史、Referer、代理日志）；
  前端 `consumeCallbackToken` 由同步解析改为 `exchangeCallbackCode` 异步兑换。

### Fixed
- 配额查询 `resolve_limits` 的同步 DB 调用阻塞事件循环，高并发下拖死整个进程（含健康检查）：
  改为独立线程池执行，避免与请求级线程池的令牌自锁。
- 数据库/Redis 半死（TCP 可连但不回包）时就绪探针卡住事件循环，导致 `/health/live` 超时、
  容器被误判重启。
- 进程重启后已注册的 MCP Server 连接不再重建，接口仍报 `running` 但工具一律
  `MCP server not connected`（连接只存在内存，`startup` 未从数据库恢复）。
- 匿名模式下请求体 `user_id` 与 `X-User-Id` 被占位身份 `anonymous` 覆盖，
  导致用量与审计无法按用户归集。

## [0.3.0] - 2026-12-04 — Phase 3：生态与商业化准备

### Added
- **可插拔插件体系**（`agent_runtime/plugins.py`）：
  - 自定义工具校验器注册表与执行链；内置白名单、RBAC 校验组装为链首，任一校验抛 `PermissionError` / `ValueError` 即拒绝调用。
  - 自定义成本策略注册表；默认策略按全局输入/输出单价计价（十进制、保留 6 位小数），可注册分级定价/按工具加价/包月抵扣策略并设为默认。
- **企业版能力探测骨架**（`agent_runtime/enterprise.py`）：`ENTERPRISE_*` 开关映射为能力清单；约定闭源包 `slm_mcp_flow_enterprise`，开启后尝试导入，缺失或初始化异常时静默回退社区版、不阻断启动。
- **企业版配置占位**：`ENTERPRISE_EDITION / ENTERPRISE_SLA / ENTERPRISE_HA_CLUSTER / ENTERPRISE_EXTERNAL_SSO / ENTERPRISE_SUPPORT_PLAN`，可经 `.env` 覆盖。
- **接口**：
  - `GET /api/enterprise/features`：版本（community/enterprise）、闭源扩展加载状态、能力开关与归属。
  - `GET /api/plugins`：已注册校验器与成本策略只读清单、当前默认策略。
- **前端页面**：企业版能力状态页、插件体系观测页；首页概览卡片汇总版本、闭源扩展、校验器与成本策略数量，点击跳转对应页。
- **文档**：POC 公开案例模板 `docs/case-study-template.md`；闭源包对接约定 `docs/enterprise-extension-contract.md`；商业化 readiness 差距清单 `docs/commercial-readiness.md`。
- 插件体系单元测试：校验器链顺序与拒绝、默认/自定义成本策略、只读注册表导出。
- SSO 身份映射公开扩展点（`security/sso.py`）：`SSOIdentity` 归一化身份模型、`ClaimsMapper` 协议、默认 claims 映射器与注册表；企业闭源包可注册自定义映射，未注册时回退社区版默认实现。
- **开源发布合规**：新增 Apache-2.0 `LICENSE` 与 `NOTICE`（含第三方依赖与企业版边界说明）；README 顶部标注协议并明确社区版/企业闭源包能力边界。

### Changed
- 项目更名为 **slm-mcp-flow**（Python 包名 `slm_mcp_flow`、企业闭源包 `slm_mcp_flow_enterprise`），同步更新包目录、导入名、Redis 命名空间、前端标题与全部文档。
- 成本计价（`billing.calc_cost`）委托注册的成本策略，签名扩展可选 `context` 参数，向后兼容。
- 工具代理校验由直连白名单/RBAC 方法改为经校验器链统一执行。
- README 补充开源版/企业版能力矩阵、插件接入示例与企业版加载骨架说明。
- 启动安全告警：检测到占位 `JWT_SECRET` 或匿名放行开启时，在启动日志输出 warning；README 新增生产部署加固清单，`.env.example` 强化密钥/匿名/CORS 安全注释。

### Fixed
- 后端 Dockerfile 调整为先拷贝 `src` 再安装，避免 editable 安装阶段源码尚未进入镜像导致构建失败。
- 数据库引擎显式锁定 `psycopg2` 方言，规避新版 SQLAlchemy 默认探测 psycopg3（`psycopg` 模块）而报 `ModuleNotFoundError`。
- 前端 Vite 代理在 Compose 部署下指向后端服务名 `backend:8080`，修正容器内 `localhost` 误指前端自身；宿主本地 `npm run dev` 仍可用 `localhost:8080`。
- 移除 qdrant 容器内基于 `wget` 的健康检查（官方镜像不含 `wget`/`curl`），后端对 qdrant 依赖改为 `service_started`，就绪状态由后端 `/health/ready` 判定。
- 前端 Dockerfile 拷贝 `package-lock.json` 并改用 `npm ci`，保证依赖可复现安装。
- 嵌入客户端关闭 tiktoken 上下文长度预检分块（`check_embedding_ctx_length=False`），修复 Ollama 等 OpenAI 兼容嵌入端点返回 400。
- 嵌入向量维度改为可配置项 `EMBEDDING_DIM`（默认 1536），与所选嵌入模型对齐，Qdrant 集合按该维度创建。
- 长期记忆检索改用 qdrant-client 1.20 的 `query_points` API，移除已废弃的 `search` 调用。
- MCP 客户端适配 mcp 2.x：stdio 改用 `StdioServerParameters` 传参（`stdio_client` 不再接受 `env` 关键字）；`ClientSession` 进入上下文启动 dispatcher、退出用 `__aexit__` 清理（移除 2.x 已删除的 `session.close()`）；活性探测由 `session.ping()` 改为 `session.send_ping()`。
- 工具 schema 取值兼容 mcp 2.x：MCP 工具 Python 对象属性为 `input_schema`（线别序列别名 `inputSchema`），工具代理优先读取 `input_schema`，避免取不到时回退空 schema 而漏声明工具参数。
- 工具实参归一化：调用 MCP 工具前解包单键 `kwargs` 信封（`{"kwargs": {...}}` → `{...}`），兼容部分模型/自由形参绑定把全部实参整体包进 `kwargs` 的发送方式，避免桩侧 pydantic 校验缺参。
- OIDC 登录加固：授权请求携带并回验 `nonce` 防重放；id_token 校验增加时钟偏移容忍（`OIDC_LEEWAY_SECONDS`）；外部 claims 经公开映射点归一化为身份；登录成功/失败写 `oidc_login` 审计；内部会话记录携带群组信息。

### Notes
- 企业版四项增值（SLA 保障、HA 集群、多 IdP/SCIM、专属支持）仍为闭源待实现；开源仓库仅保留开关、探测与兜底骨架。

## [0.2.0] — 增强迭代 A–K（开发回溯）

### Added
- **可视化工作流画布**（A）：ReactFlow 开始/大模型/MCP 工具/条件分支节点，模板持久化与试运行；后续扩展子图、循环节点及嵌套编辑器。
- **多租户隔离**（B）：`X-Tenant-Id` 解析，MCP 服务/审计/用量/RBAC/模板按租户过滤落库。
- **SSO / OIDC 登录**（C）：授权码换 token、内部会话 JWT、Redis 会话吊销；外部 `id_token` JWKS 签名与 `iss/aud/exp` 严格验签（F2）。
- **高可用与集群化预留**（D）：就绪探针检查 DB/Redis/Qdrant，连接池参数外置，快照/会话外置 Redis 支持跨实例共享。
- **状态/会话外置 Redis**（E1）：任务快照、OIDC state、登录会话统一 Redis 命名空间。
- **租户配额与限流**（E2、F3、J2）：每分钟滑动窗口限流、每日调用/Token 配额；租户级配额覆盖配置表，读取优先级「租户覆盖 > 全局默认」。
- **通用 DAG 执行引擎**（E3、G2、H2）：`start/llm/tool/condition/subgraph/loop` 节点调度；同层并行 fan-out 与 join 汇聚；嵌套子图；受限循环（迭代次数暴露、输出变量回写、退出条件）。
- **stdio sidecar 监管**（E4、F1、G1、H1）：`local`/`sidecar` 双模式；sidecar 经 HTTP 拉起/回收独立进程，远程 endpoint 经 SSE 接入；连接健康检查与自动重启。
- **SLA 指标与告警**（E4、I2、K1）：工具耗时/成功率/状态落库，慢调用与失败告警；连续失败聚合告警；失败计数与活跃告警状态 Redis 跨副本共享，不可用时进程内兜底。
- **工作流版本与灰度发布**（K2）：模板版本/状态/灰度比例，发布可设灰度，按请求哈希分桶命中；归档、克隆为新版本草稿。

## [0.1.0] — Phase 1 MVP

### Added
- MCP 服务注册与工具发现，stdio / sse 双传输，连接生命周期管理。
- LangGraph 标准工具调用闭环循环；失败重试与降级返回，不中断图执行。
- 服务级工具白名单 + RBAC 角色工具授权；参数敏感信息脱敏与审计落库。
- 每步 Redis 快照与 `task_id` 断点恢复；Qdrant 长期记忆召回与写入。
- Token 成本自动计量，按天/用户/工具聚合报表；十进制计价避免浮点误差。
- FastAPI 全局异常处理、CORS、SSE 错误事件下发、Pydantic 入参校验；React 调试对话、MCP 管理、RBAC 管理、成本报表、审计日志前端页。

## 发版说明

- 新增能力在对应版本 **Added** 下记录；行为不兼容或实现调整记入 **Changed**；缺陷修复记入 **Fixed**。
- 下一版本规划见 README「后续候选」与 `docs/commercial-readiness.md`。
