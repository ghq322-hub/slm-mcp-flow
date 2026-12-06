# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.
"""连接路由钩子（扩展点）。

背景：``mcp_manager`` 是进程内单例，MCP 连接（尤其 stdio 子进程）只属于建立它的那个
进程。多副本部署时，请求被负载均衡到"没有这条连接"的副本，用户看到的是
``MCP server not connected`` —— 既不知道原因，也不知道该找谁。

本模块只做一件事：**在连接不可用时，把"谁持有它"的信息交出来**。社区版不注册钩子，
行为与之前完全一致；商业版（或任何自建网关）注册 ``ConnectionRouter`` 后，工具调用失败
会变成 ``McpServerOnOtherReplica``，携带持有者 endpoint，调用方可以据此重定向。

刻意不在这里做转发：转发涉及鉴权、超时、幂等、审计归属，属于网关层的职责，
开源库不应替上层决定。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

__all__ = [
    "RouteDecision",
    "ConnectionRouter",
    "McpServerOnOtherReplica",
    "register_connection_router",
    "clear_connection_router",
    "get_connection_router",
    "resolve_route",
    "install_exception_handler",
]


@dataclass(frozen=True)
class RouteDecision:
    """``owner_endpoint`` 为空表示"查不到归属"，与"本副本持有"是两种不同结论。"""

    owner_endpoint: Optional[str] = None

    @property
    def known(self) -> bool:
        return bool(self.owner_endpoint)


ConnectionRouter = Callable[[int], Awaitable[Optional[RouteDecision]]]

_router: Optional[ConnectionRouter] = None


class McpServerOnOtherReplica(RuntimeError):
    """连接不在本副本，且已知归属副本。"""

    def __init__(self, server_id: int, owner_endpoint: str) -> None:
        self.server_id = server_id
        self.owner_endpoint = owner_endpoint
        super().__init__(
            f"server {server_id} is held by replica {owner_endpoint}; "
            "route the request there instead of retrying locally"
        )


def register_connection_router(router: Optional[ConnectionRouter]) -> None:
    global _router
    _router = router


def clear_connection_router() -> None:
    global _router
    _router = None


def get_connection_router() -> Optional[ConnectionRouter]:
    return _router


async def resolve_route(server_id: int) -> Optional[RouteDecision]:
    """问路由钩子"这个 server 现在归谁"。

    钩子自身出错按"查不到"处理：路由信息缺失不能让工具调用从"连接失败"变成
    "500 未知异常"，否则排查方向会被带偏。
    """
    router = _router
    if router is None:
        return None
    try:
        return await router(server_id)
    except Exception:
        return None


def install_exception_handler(app) -> None:
    """把"连接在别的副本"翻译成 409 + 归属信息，而不是朴素 500。

    只在注册了路由钩子时才有意义；未注册时该异常不会出现。
    """
    from fastapi import Request
    from fastapi.responses import JSONResponse

    @app.exception_handler(McpServerOnOtherReplica)
    async def _handler(request: Request, exc: McpServerOnOtherReplica) -> JSONResponse:  # noqa: ANN001
        return JSONResponse(
            status_code=409,
            content={
                "detail": "mcp_server_on_other_replica",
                "server_id": exc.server_id,
                "owner_endpoint": exc.owner_endpoint,
            },
            headers={"X-MCP-Owner-Endpoint": exc.owner_endpoint},
        )