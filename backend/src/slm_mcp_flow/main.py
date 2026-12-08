# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import time

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from slm_mcp_flow.api.audit import router as audit_router
from slm_mcp_flow.api.auth import router as auth_router
from slm_mcp_flow.api.enterprise import router as enterprise_router
from slm_mcp_flow.api.health import router as health_router
from slm_mcp_flow.api.internal import router as internal_router
from slm_mcp_flow.api.mcp_servers import restore_servers_from_db
from slm_mcp_flow.api.mcp_servers import router as mcp_router
from slm_mcp_flow.api.monitoring import router as monitoring_router
from slm_mcp_flow.api.plugins import router as plugins_router
from slm_mcp_flow.api.quota_admin import router as quota_admin_router
from slm_mcp_flow.api.rbac import router as rbac_router, seed_default_roles, seed_local_admin
from slm_mcp_flow.api.tasks import router as task_router
from slm_mcp_flow.api.usage import router as usage_router
from slm_mcp_flow.api.workflows import router as workflow_router
from slm_mcp_flow.db.session import SessionLocal
from slm_mcp_flow.config import settings
from slm_mcp_flow.db.session import Base, engine
from slm_mcp_flow.db.tenant import get_tenant_id
from slm_mcp_flow.mcp_gateway.manager import mcp_manager
from slm_mcp_flow.mcp_gateway.routing import install_exception_handler as install_mcp_route_handler
from slm_mcp_flow.utils.logger import logger, setup_logging
from slm_mcp_flow.utils.trace import REQUEST_ID_HEADER, SecurityHeadersMiddleware, TraceMiddleware

setup_logging()
# 开发兜底：首次本地启动自动建表；生产环境以 Alembic 迁移为准（`alembic upgrade head`）。
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SLM MCP Flow", version="0.6.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # 让前端能读到追踪 ID，便于用户反馈问题时对日志
    expose_headers=[REQUEST_ID_HEADER],
)


# 安全响应头与请求追踪都用纯 ASGI 中间件：BaseHTTPMiddleware 会把下游应用放进独立任务，
# 与 MCP stdio 客户端内部的 anyio task group 冲突（cancel scope 归属错乱），实测会导致
# 注册 MCP 服务后连接立即断开。
app.add_middleware(SecurityHeadersMiddleware, enabled=settings.SECURITY_HEADERS_ENABLED)
app.add_middleware(TraceMiddleware)

app.include_router(health_router)
app.include_router(auth_router, prefix="/api")
app.include_router(mcp_router, prefix="/api")
app.include_router(audit_router, prefix="/api")
app.include_router(task_router, prefix="/api")
app.include_router(rbac_router, prefix="/api")
app.include_router(usage_router, prefix="/api")
app.include_router(quota_admin_router, prefix="/api")
app.include_router(workflow_router, prefix="/api")
app.include_router(monitoring_router, prefix="/api")
app.include_router(enterprise_router, prefix="/api")
app.include_router(plugins_router, prefix="/api")
# 副本间内部调用：自带 /api/internal 前缀，靠共享 token 鉴权（未启用时返回 503）
app.include_router(internal_router)

# 多副本：连接在别的副本时返回 409 + 归属 endpoint，而不是朴素 500
install_mcp_route_handler(app)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"detail": "internal server error", "error": str(exc)},
    )


def _emit_security_warnings() -> None:
    """启动时输出安全默认值告警：占位密钥与匿名放行仅适合本地演示。"""
    if settings.using_default_jwt_secret:
        logger.warning(
            "insecure_default_jwt_secret",
            hint="JWT_SECRET 仍为开发默认值；生产环境必须通过环境变量覆盖为随机长串"
            "（建议 >=32 字节），否则内部会话可被伪造。",
        )
    if settings.ANONYMOUS_ALLOWED:
        logger.warning(
            "anonymous_access_enabled",
            hint="ANONYMOUS_ALLOWED=true 允许匿名访问；生产环境应关闭并启用 OIDC 登录。",
        )


@app.get("/health")
def health():
    return {"ok": True, "version": "0.3.0"}


@app.on_event("startup")
async def startup():
    violations = settings.security_violations()
    if violations:
        for item in violations:
            logger.error("insecure_production_config", detail=item)
        raise RuntimeError("生产环境存在不安全配置，拒绝启动：" + "；".join(violations))
    _emit_security_warnings()
    db = SessionLocal()
    try:
        seed_default_roles(db)
        # 本地登录：首次启动建管理员账号（已有同名用户则不覆盖口令）
        seed_local_admin(db)
    finally:
        db.close()
    # 连接只存在进程内存，重启后必须按库里记录重建，否则已注册服务全部不可用
    try:
        stats = await restore_servers_from_db()
        logger.info("mcp_servers_restore_done", **stats)
    except Exception as e:  # noqa: BLE001 - 恢复失败不阻断对外服务
        logger.error("mcp_servers_restore_error", error=str(e))
    mcp_manager.start_health_monitor()


@app.on_event("shutdown")
async def shutdown():
    await mcp_manager.close_all()


if __name__ == "__main__":
    uvicorn.run("slm_mcp_flow.main:app", host="0.0.0.0", port=8080, reload=False)
