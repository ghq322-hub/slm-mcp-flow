# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""请求追踪上下文：request_id / tenant / task_id。

设计要点：
- request_id 优先复用调用方传入的 `X-Request-Id`（网关/前端串联用），非法则新生成；
- 用 contextvars 承载，同一次请求内所有日志（含异步子任务）自动带上追踪字段；
- 通过 structlog 的 merge_contextvars 注入，不改变现有日志调用点。
"""
import re
import time
import uuid

import structlog
from starlette.requests import Request

from slm_mcp_flow.db.tenant import get_tenant_id
from slm_mcp_flow.utils.logger import logger

# 调用方传入的追踪 ID 限制长度与字符集，避免日志注入与超长 header
_TRACE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

REQUEST_ID_HEADER = "X-Request-Id"


def new_request_id() -> str:
    return uuid.uuid4().hex


def sanitize_request_id(raw: str | None) -> str:
    """接受合法的外部追踪 ID，否则生成新的。"""
    if raw:
        candidate = raw.strip()
        if _TRACE_ID_RE.match(candidate):
            return candidate
    return new_request_id()


def bind_request_context(request_id: str, tenant: str | None = None) -> None:
    structlog.contextvars.bind_contextvars(request_id=request_id)
    if tenant:
        structlog.contextvars.bind_contextvars(tenant=tenant)


def bind_task_id(task_id: str | None) -> None:
    if task_id:
        structlog.contextvars.bind_contextvars(task_id=task_id)


def clear_request_context() -> None:
    structlog.contextvars.clear_contextvars()


async def trace_middleware(request: Request, call_next):
    """为每个请求绑定追踪 ID 与租户，写回响应头，并记录耗时与状态码。

    - 入站 `X-Request-Id` 合法则复用（网关/前端串联），否则新生成；
    - 追踪字段经 contextvars 注入 structlog，本次请求内所有日志自动携带；
    - 成功失败都清理上下文，避免串到别的请求。
    """
    request_id = sanitize_request_id(request.headers.get(REQUEST_ID_HEADER))
    request.state.request_id = request_id
    clear_request_context()
    bind_request_context(request_id, get_tenant_id(request))
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.error(
            "request_failed",
            method=request.method,
            path=request.url.path,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )
        clear_request_context()
        raise

    response.headers[REQUEST_ID_HEADER] = request_id
    logger.info(
        "request_finished",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
    )
    clear_request_context()
    return response