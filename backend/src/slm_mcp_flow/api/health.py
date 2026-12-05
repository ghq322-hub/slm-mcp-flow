# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""健康检查：/live 存活探针（进程在跑），/ready 就绪探针（依赖可连通）。

就绪探针的三条硬约束（故障演练中踩过坑）：
1. 不能阻塞事件循环——同步 DB/Qdrant 调用必须放线程里跑，否则中间件"无响应"时
   一个探针就能把整个进程（含 /health/live）拖死，探针失败进而触发无谓重启。
2. 必须有硬超时——依赖处于半死状态（TCP 连得上但不回包）时，靠超时兜底而不是等 TCP。
3. 不能占用业务连接池——用独立的 NullPool 引擎做探测，避免探针与业务请求互相拖累。
"""
import asyncio
from typing import Any, Awaitable, Callable, Dict

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from slm_mcp_flow.config import settings
from slm_mcp_flow.db.redis import redis_client
from slm_mcp_flow.db.session import engine, normalized_url

router = APIRouter(tags=["health"])

_health_engine: Any = None
_health_qdrant: QdrantClient | None = None


def _probe_engine() -> Any:
    """独立探测引擎：NullPool + 连接超时，探测既不排队也不长时间挂住。"""
    global _health_engine
    if _health_engine is None:
        url = normalized_url()
        if url.startswith("sqlite"):
            _health_engine = engine
        else:
            _health_engine = create_engine(
                url,
                poolclass=NullPool,
                connect_args={"connect_timeout": max(1, int(settings.HEALTH_PROBE_TIMEOUT))},
            )
    return _health_engine


def _probe_qdrant_client() -> QdrantClient:
    global _health_qdrant
    if _health_qdrant is None:
        _health_qdrant = QdrantClient(url=settings.QDRANT_URL, timeout=settings.HEALTH_PROBE_TIMEOUT)
    return _health_qdrant


def _check_db() -> str:
    with _probe_engine().connect() as conn:
        conn.execute(text("SELECT 1"))
    return "ok"


async def _check_redis() -> str:
    await redis_client.ping()
    return "ok"


def _check_qdrant() -> str:
    _probe_qdrant_client().get_collections()
    return "ok"


async def _run_probe(name: str, probe: Callable[[], Any]) -> Dict[str, str]:
    """跑单条探测：同步函数丢线程池，整体加硬超时；异常/超时都折算成 error 文案。

    用 asyncio.wait 而不是 asyncio.wait_for：线程里的阻塞调用无法被取消，
    wait_for 会一直等到线程返回，超时形同虚设。这里到点就返回，让卡住的线程
    自行结束（连接超时由 connect_args / client timeout 兜底）。
    """
    if asyncio.iscoroutinefunction(probe):
        task = asyncio.ensure_future(probe())
    else:
        task = asyncio.ensure_future(asyncio.to_thread(probe))

    done, pending = await asyncio.wait({task}, timeout=settings.HEALTH_PROBE_TIMEOUT)
    if task in pending:
        task.cancel()
        task.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
        return {name: f"error: timeout after {settings.HEALTH_PROBE_TIMEOUT}s"}

    exc = task.exception()
    if exc is not None:
        return {name: f"error: {exc}"}
    return {name: task.result()}


@router.get("/health/live")
def live():
    return {"ok": True}


@router.get("/health/ready")
async def ready():
    parts = await asyncio.gather(
        _run_probe("db", _check_db),
        _run_probe("redis", _check_redis),
        _run_probe("qdrant", _check_qdrant),
    )
    checks: Dict[str, str] = {}
    for part in parts:
        checks.update(part)
    ok = all(value == "ok" for value in checks.values())
    return JSONResponse(status_code=200 if ok else 503, content={"ok": ok, "checks": checks})