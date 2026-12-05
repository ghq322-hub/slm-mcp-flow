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
from slm_mcp_flow.api.mcp_servers import router as mcp_router
from slm_mcp_flow.api.monitoring import router as monitoring_router
from slm_mcp_flow.api.plugins import router as plugins_router
from slm_mcp_flow.api.quota_admin import router as quota_admin_router
from slm_mcp_flow.api.rbac import router as rbac_router, seed_default_roles
from slm_mcp_flow.api.tasks import router as task_router
from slm_mcp_flow.api.usage import router as usage_router
from slm_mcp_flow.api.workflows import router as workflow_router
from slm_mcp_flow.db.session import SessionLocal
from slm_mcp_flow.config import settings
from slm_mcp_flow.db.session import Base, engine
from slm_mcp_flow.db.tenant import get_tenant_id
from slm_mcp_flow.mcp_gateway.manager import mcp_manager
from slm_mcp_flow.utils.logger import logger, setup_logging
from slm_mcp_flow.utils.trace import REQUEST_ID_HEADER, trace_middleware

setup_logging()
# 开发兜底：首次本地启动自动建表；生产环境以 Alembic 迁移为准（`alembic upgrade head`）。
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SLM MCP Flow", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # 让前端能读到追踪 ID，便于用户反馈问题时对日志
    expose_headers=[REQUEST_ID_HEADER],
)


@app.middleware("http")
async def trace_request(request: Request, call_next):
    """请求追踪：注入 X-Request-Id 并在日志中串联（实现见 utils/trace.py）。"""
    return await trace_middleware(request, call_next)


@app.middleware("http")
async def apply_security_headers(request: Request, call_next):
    """在响应上写入基础安全响应头，可经 SECURITY_HEADERS_ENABLED 关闭。"""
    response = await call_next(request)
    if settings.SECURITY_HEADERS_ENABLED:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response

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
def startup():
    violations = settings.security_violations()
    if violations:
        for item in violations:
            logger.error("insecure_production_config", detail=item)
        raise RuntimeError("生产环境存在不安全配置，拒绝启动：" + "；".join(violations))
    _emit_security_warnings()
    db = SessionLocal()
    try:
        seed_default_roles(db)
    finally:
        db.close()
    mcp_manager.start_health_monitor()


@app.on_event("shutdown")
async def shutdown():
    await mcp_manager.close_all()


if __name__ == "__main__":
    uvicorn.run("slm_mcp_flow.main:app", host="0.0.0.0", port=8080, reload=False)
