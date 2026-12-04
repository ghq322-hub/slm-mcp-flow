# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""健康检查：/live 存活探针（进程在跑），/ready 就绪探针（依赖可连通）。"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from slm_mcp_flow.agent_runtime.memory import _get_client
from slm_mcp_flow.db.redis import redis_client
from slm_mcp_flow.db.session import engine

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live():
    return {"ok": True}


@router.get("/health/ready")
async def ready():
    checks: dict[str, str] = {}
    ok = True

    # 数据库
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["db"] = "ok"
    except Exception as e:
        checks["db"] = f"error: {e}"
        ok = False

    # Redis
    try:
        await redis_client.ping()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {e}"
        ok = False

    # Qdrant
    try:
        _get_client().get_collections()
        checks["qdrant"] = "ok"
    except Exception as e:
        checks["qdrant"] = f"error: {e}"
        ok = False

    return JSONResponse(status_code=200 if ok else 503, content={"ok": ok, "checks": checks})
