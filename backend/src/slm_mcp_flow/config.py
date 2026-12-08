# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from pydantic_settings import BaseSettings, SettingsConfigDict

# 仅用于本地开发的占位 JWT 密钥；生产环境必须通过环境变量覆盖。
DEV_DEFAULT_JWT_SECRET = "dev-insecure-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 运行环境：development（本地演示，允许不安全默认值，仅告警）/
    # production（生产，不安全默认值直接阻断启动）。
    APP_ENV: str = "development"
    # 是否在响应上写入基础安全响应头（X-Content-Type-Options / X-Frame-Options / Referrer-Policy）
    SECURITY_HEADERS_ENABLED: bool = True

    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/slm_mcp_flow"
    REDIS_URL: str = "redis://localhost:6379/0"
    QDRANT_URL: str = "http://localhost:6333"
    # 数据库连接池（集群化可调）
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE: int = 1800
    # 就绪探针单依赖超时（秒）：超时即判不就绪，避免中间件无响应时拖死探针
    HEALTH_PROBE_TIMEOUT: float = 2.0
    OPENAI_BASE_URL: str = "http://localhost:8000/v1"
    OPENAI_API_KEY: str = "dummy"
    MODEL_NAME: str = "qwen"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    # 嵌入向量维度，需与所选嵌入模型一致（OpenAI text-embedding-3-small=1536，bge-m3=1024）
    EMBEDDING_DIM: int = 1536
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    LOG_LEVEL: str = "INFO"
    MCP_CALL_TIMEOUT: int = 30
    # 工具调用重试 / 降级
    TOOL_MAX_RETRIES: int = 2
    TOOL_RETRY_BACKOFF: float = 0.5
    # 成本计量：每百万 token 单价（示例值，按实际模型调整）
    PRICE_INPUT_PER_M: float = 0.8
    PRICE_OUTPUT_PER_M: float = 2.0

    # ---------- 租户配额与限流（-1 表示不限） ----------
    QUOTA_DAILY_CALLS: int = -1        # 每租户每日任务调用次数上限
    QUOTA_DAILY_TOKENS: int = -1       # 每租户每日 token 总量上限
    RATE_LIMIT_PER_MINUTE: int = -1    # 每租户每分钟请求数上限

    # ---------- SLA / 告警 ----------
    SLA_SLOW_MS: int = 5000            # 工具调用超过该耗时记慢调用告警
    FAILURE_ALERT_THRESHOLD: int = 3    # 同一工具连续失败达该次数才聚合为一条告警
    # stdio MCP 进程模式：local=进程内子进程；sidecar=外置独立进程
    MCP_STDIO_MODE: str = "local"
    # sidecar 模式下独立进程管理服务的基础地址（如 http://mcp-sidecar:9100）
    MCP_SIDECAR_URL: str = ""
    # MCP 连接健康检查与自动重启
    HEALTH_CHECK_ENABLED: bool = True
    HEALTH_CHECK_INTERVAL: int = 15        # 探测间隔（秒）
    HEALTH_CHECK_MAX_RESTART: int = 3      # 单连接最大自动重启次数，超过置为 error

    # ---------- SSO / OIDC ----------
    OIDC_ENABLED: bool = False
    OIDC_DISCOVERY_URL: str = ""          # 例如 https://idp.example.com/.well-known/openid-configuration
    OIDC_CLIENT_ID: str = ""
    OIDC_CLIENT_SECRET: str = ""
    OIDC_REDIRECT_URI: str = "http://localhost:5173/auth/callback"
    JWT_SECRET: str = DEV_DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720
    # 未启用 OIDC 时是否允许匿名访问（MVP 默认放行）
    ANONYMOUS_ALLOWED: bool = True

    # ---------- 本地账号密码登录（社区版开箱可用） ----------
    # 开启后前端展示登录页，账号存 rbac_users.password_hash；
    # 生产环境建议关闭本项、改走 OIDC，避免弱口令风险。
    LOCAL_AUTH_ENABLED: bool = True
    # 首次启动自动创建的管理员账号（仅当该用户名不存在时创建）
    LOCAL_ADMIN_USERNAME: str = "admin"
    LOCAL_ADMIN_PASSWORD: str = "admin123"
    # 是否校验外部 id_token 签名/iss/aud/exp；联调 IdP 不便时可临时关闭
    OIDC_VERIFY_SIGNATURE: bool = True
    # 可选覆盖项：留空则取 discovery 文档中的 issuer / jwks_uri
    OIDC_ISSUER: str = ""
    OIDC_JWKS_URL: str = ""
    # 时钟偏移容忍（秒），用于 exp/iat 校验吸收 IdP 与本机时钟差
    OIDC_LEEWAY_SECONDS: int = 30
    # 是否在授权请求中携带 nonce 并回验 id_token nonce（防重放/绑定）
    OIDC_NONCE_ENABLED: bool = True
    # 外部 claims 字段名映射：不同 IdP 把身份/角色/群组放在不同 claim 下
    OIDC_CLAIM_SUB: str = "sub"
    OIDC_CLAIM_EMAIL: str = "email"
    OIDC_CLAIM_NAME: str = "name"
    OIDC_CLAIM_ROLES: str = "roles"
    OIDC_CLAIM_GROUPS: str = "groups"
    # 从该 claim 解析租户标识；留空则统一落到默认租户（多租户/多 IdP 增强属企业版）
    OIDC_CLAIM_TENANT: str = ""

    # ---------- 企业版增值包（闭源，开源版默认关闭） ----------
    # 下列为企业版能力开关占位：开源仓库仅保留社区版基础能力，
    # 增强实现随企业版闭源包交付；开关置 True 时由企业版模块读取。
    ENTERPRISE_EDITION: bool = False        # 是否加载企业版闭源增值模块
    ENTERPRISE_SLA: bool = False             # 企业级 SLA 保障等级（开源版仅提供基础慢调用/失败告警指标）
    ENTERPRISE_HA_CLUSTER: bool = False      # 高可用集群：多副本调度、故障转移与状态复制
    ENTERPRISE_EXTERNAL_SSO: bool = False    # 外部 SSO 增强：多 IdP、SCIM 账号生命周期、群组映射
    ENTERPRISE_SUPPORT_PLAN: str = ""        # 专属技术支持档位（商业授权项，不含在开源代码内）

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def using_default_jwt_secret(self) -> bool:
        """是否仍在使用开发占位 JWT 密钥（生产部署必须为 False）。"""
        return self.JWT_SECRET == DEV_DEFAULT_JWT_SECRET

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.strip().lower() == "production"

    @property
    def cors_allows_wildcard(self) -> bool:
        return any(origin.strip() == "*" for origin in self.cors_origin_list)

    def security_violations(self) -> list[str]:
        """返回生产环境下不允许的不安全配置项；空列表表示合规。

        开发环境（APP_ENV=development）不做阻断，仅在启动时输出告警。
        """
        if not self.is_production:
            return []
        problems: list[str] = []
        if self.using_default_jwt_secret:
            problems.append("JWT_SECRET 仍为开发占位值，生产必须替换为随机长串（建议 >=32 字节）")
        if self.ANONYMOUS_ALLOWED:
            problems.append("ANONYMOUS_ALLOWED=true 允许匿名访问，生产必须关闭并启用 OIDC")
        if self.cors_allows_wildcard:
            problems.append("CORS_ORIGINS 包含通配源 '*'，生产必须列出实际前端来源域名")
        if not self.OIDC_ENABLED:
            problems.append("OIDC_ENABLED=false，生产环境必须启用 OIDC 登录")
        if not self.OIDC_VERIFY_SIGNATURE:
            problems.append("OIDC_VERIFY_SIGNATURE=false 跳过 id_token 验签，生产必须保持开启")
        if self.LOCAL_AUTH_ENABLED and self.LOCAL_ADMIN_PASSWORD == "admin123":
            problems.append("LOCAL_ADMIN_PASSWORD 仍为默认口令，生产必须改掉或关闭 LOCAL_AUTH_ENABLED")
        return problems


settings = Settings()
