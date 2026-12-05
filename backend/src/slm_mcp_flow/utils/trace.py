# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the License for the specific language governing permissions and
# limitations under the License.

"""请求追踪上下文：request_id / tenant / task_id。

设计要点：
- request_id 优先复用调用方传入的 `X-Request-Id`（网关/前端串联用），非法则新生成；
- 用 contextvars 承载，同一次请求内所有日志（自动异步子任务）都带追踪字段；
- 通过 structlog 的 merge_contextvars 注入，不改变现有日志调用点；
- 中间件实现为**纯 ASGI**（不用 `BaseHTTPMiddleware`）：后者会把下游应用放进独立任务，
  与 MCP stdio 客户端里的 anyio task group 冲突，实测报
  "Attempted to exit a cancel scope that isn't the current task's current cancel scope"。
"""
import re
import time
import uuid
from typing import Any, Awaitable, Callable, Dict, MutableMapping

import structlog
from starlette.datastructures import MutableHeaders

from slm_mcp_flow.utils.logger import logger

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]

# 调用方传入的追踪 ID 限制长度与字符集，避免日志注入与超长 header
_TRACE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

REQUEST_ID_HEADER = "X-Request-Id"
_DEFAULT_TENANT = "default"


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


class TraceMiddleware:
    """ASGI 中间件：绑定追踪上下文、写回 `X-Request-Id`、记录请求耗时。"""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers: Dict[str, str] = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        request_id = sanitize_request_id(headers.get(REQUEST_ID_HEADER.lower()))
        tenant = (headers.get("x-tenant-id") or "").strip() or _DEFAULT_TENANT
        # 供 Request.state.request_id 读取（Starlette 的 state 就挂在 scope 上）
        scope.setdefault("state", {})["request_id"] = request_id

        clear_request_context()
        bind_request_context(request_id, tenant)
        started = time.perf_counter()
        status_code = {"value": 500}

        async def send_with_trace(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_code["value"] = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_trace)
        except Exception:
            logger.error(
                "request_failed",
                method=scope.get("method"),
                path=scope.get("path"),
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            clear_request_context()
            raise

        logger.info(
            "request_finished",
            method=scope.get("method"),
            path=scope.get("path"),
            status_code=status_code["value"],
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )
        clear_request_context()


class SecurityHeadersMiddleware:
    """ASGI 中间件：写入基础安全响应头（同样不用 BaseHTTPMiddleware）。"""

    _HEADERS = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
    }

    def __init__(self, app: Any, enabled: bool = True) -> None:
        self.app = app
        self.enabled = enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled:
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for key, value in self._HEADERS.items():
                    headers.setdefault(key, value)
            await send(message)

        await self.app(scope, receive, send_with_headers)