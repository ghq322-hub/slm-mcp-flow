# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""连接路由钩子：默认无行为，注册后把"连接不在本副本"说清楚。

重点覆盖"钩子是扩展点"这件事本身：
- 不注册时行为与旧版一致（仍抛 RuntimeError）；
- 注册后只改变**失败信息**，本地有连接时完全不查钩子；
- 钩子自己报错不能污染调用链。
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from slm_mcp_flow.mcp_gateway import routing
from slm_mcp_flow.mcp_gateway.routing import (
    McpServerOnOtherReplica,
    RouteDecision,
    clear_connection_router,
    get_connection_router,
    install_exception_handler,
    register_connection_router,
    resolve_route,
)


@pytest.fixture(autouse=True)
def _clean_router():
    clear_connection_router()
    yield
    clear_connection_router()


@pytest.mark.asyncio
async def test_no_router_means_no_route():
    assert get_connection_router() is None
    assert await resolve_route(1) is None


@pytest.mark.asyncio
async def test_router_returning_owner():
    async def router(server_id: int):
        return RouteDecision(owner_endpoint="http://replica-a:8000") if server_id == 7 else None

    register_connection_router(router)
    decision = await resolve_route(7)
    assert decision is not None and decision.known
    assert decision.owner_endpoint == "http://replica-a:8000"
    assert await resolve_route(8) is None


@pytest.mark.asyncio
async def test_router_exception_degrades_to_unknown():
    """钩子挂了按"查不到"处理：不能让排查方向从连接问题变成未知异常。"""

    async def boom(server_id: int):
        raise RuntimeError("redis down")

    register_connection_router(boom)
    assert await resolve_route(1) is None


def test_clear_router_restores_community_behaviour():
    async def router(server_id: int):
        return RouteDecision(owner_endpoint="http://a")

    register_connection_router(router)
    assert get_connection_router() is not None
    clear_connection_router()
    assert get_connection_router() is None


@pytest.mark.asyncio
async def test_route_decision_known_requires_endpoint():
    assert RouteDecision().known is False
    assert RouteDecision(owner_endpoint="http://a:8000").known is True


def test_exception_carries_server_and_owner():
    exc = McpServerOnOtherReplica(3, "http://replica-b:8000")
    assert exc.server_id == 3
    assert exc.owner_endpoint == "http://replica-b:8000"
    assert "http://replica-b:8000" in str(exc)


def test_exception_handler_returns_409_with_owner():
    app = FastAPI()
    install_exception_handler(app)

    @app.get("/boom")
    def boom():
        raise McpServerOnOtherReplica(5, "http://replica-c:8000")

    with TestClient(app, raise_server_exceptions=False) as client:
        resp = client.get("/boom")

    assert resp.status_code == 409
    assert resp.json() == {
        "detail": "mcp_server_on_other_replica",
        "server_id": 5,
        "owner_endpoint": "http://replica-c:8000",
    }
    assert resp.headers["X-MCP-Owner-Endpoint"] == "http://replica-c:8000"


def test_manager_exposes_local_server_ids():
    from slm_mcp_flow.mcp_gateway.manager import McpManager

    manager = McpManager()
    assert manager.local_server_ids() == []
    assert manager.has_local_connection(1) is False


@pytest.mark.asyncio
async def test_tool_proxy_reports_owner_instead_of_not_connected():
    """核心行为：没有本地连接但钩子知道归属 → 抛带 owner 的异常，而不是"未连接"。"""
    from slm_mcp_flow.db.session import SessionLocal
    from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy

    async def router(server_id: int):
        return RouteDecision(owner_endpoint="http://replica-a:8000")

    register_connection_router(router)

    db = SessionLocal()
    try:
        proxy = ToolProxy(db, tenant_id="default")
        with pytest.raises(McpServerOnOtherReplica) as exc:
            await proxy.list_tools(424242)
        assert exc.value.owner_endpoint == "http://replica-a:8000"
    finally:
        db.close()


@pytest.mark.asyncio
async def test_tool_proxy_without_router_keeps_old_error():
    from slm_mcp_flow.db.session import SessionLocal
    from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy

    db = SessionLocal()
    try:
        proxy = ToolProxy(db, tenant_id="default")
        with pytest.raises(RuntimeError) as exc:
            await proxy.list_tools(424242)
        assert not isinstance(exc.value, McpServerOnOtherReplica)
        assert "not connected" in str(exc.value)
    finally:
        db.close()


def test_route_errors_are_not_retryable():
    from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy

    assert ToolProxy._is_retryable(McpServerOnOtherReplica(1, "http://a")) is False
    assert ToolProxy._is_retryable(PermissionError("no")) is False
    assert ToolProxy._is_retryable(TimeoutError("slow")) is True


def test_routing_module_has_no_import_side_effects():
    """导入即注册会让"社区版默认无行为"这个承诺失效。"""
    assert routing.get_connection_router() is None