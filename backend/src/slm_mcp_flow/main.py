# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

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
from slm_mcp_flow.mcp_gateway.manager import mcp_manager
from slm_mcp_flow.utils.logger import logger, setup_logging

setup_logging()
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SLM MCP Flow", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
