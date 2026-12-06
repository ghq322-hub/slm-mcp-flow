# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.
"""跨副本自动转发：真 HTTP 对端 + 真 ASGI 端点，不 mock 我们的协议实现。

覆盖：未开/无 token 时不开（避免免鉴权执行入口）、转发带上 token 与 hops、
对端拒绝时回退 409、内部端点鉴权、非本副本连接拒绝、代理层选择性转发。
"""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from slm_mcp_flow.api import internal
from slm_mcp_flow.mcp_gateway import forward as fwd
from slm_mcp_flow.mcp_gateway import tool_proxy as proxy_mod
from slm_mcp_flow.mcp_gateway.routing import McpServerOnOtherReplica
from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy


class _Owner(BaseHTTPRequestHandler):
    status = 200
    last = {}

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        _Owner.last = {
            "path": self.path,
            "token": self.headers.get("X-MCP-Forward-Token"),
            "hops": self.headers.get("X-MCP-Forward-Hops"),
            "body": body,
        }
        payload = {"ok": True, "result": {"content": [{"type": "text", "text": "remote-result"}]}}
        if body.get("op") == "list":
            payload = {"ok": True, "result": [{"name": "echo", "description": "", "inputSchema": {}}]}
        if _Owner.status >= 400:
            payload = {"detail": "boom"}
        raw = json.dumps(payload).encode()
        self.send_response(_Owner.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture()
def owner(monkeypatch):
    monkeypatch.setenv("MCP_FORWARD_ENABLED", "1")
    monkeypatch.setenv("MCP_FORWARD_TOKEN", "shared-token")
    srv = HTTPServer(("127.0.0.1", 0), _Owner)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _Owner.status = 200
    _Owner.last = {}
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_enabled_without_token_is_treated_as_disabled(monkeypatch):
    monkeypatch.setenv("MCP_FORWARD_ENABLED", "1")
    monkeypatch.delenv("MCP_FORWARD_TOKEN", raising=False)
    cfg = fwd.forward_config()
    assert cfg.enabled is False, "没有共享 token 就不能开，否则等于免鉴权执行入口"


def test_forward_carries_token_and_hop_header(owner):
    result = asyncio.run(fwd.forward_tool_call(
        owner, server_id=7, tool="search", arguments={"q": "x"}, user_id="u1", request_id="r1",
        hops=0,
    ))
    assert result["content"][0]["text"] == "remote-result"
    assert _Owner.last["path"] == "/api/internal/mcp/forward"
    assert _Owner.last["token"] == "shared-token"
    assert _Owner.last["hops"] == "1"
    assert _Owner.last["body"]["hops"] == 1
    assert _Owner.last["body"]["user_id"] == "u1"
    assert _Owner.last["body"]["request_id"] == "r1"


def test_upstream_error_raises_instead_of_swallowing(owner):
    _Owner.status = 502
    with pytest.raises(fwd.ForwardError) as exc:
        asyncio.run(fwd.forward_tool_call(owner, server_id=7, tool="t", arguments={}))
    assert exc.value.reason == "upstream_502"


def test_host_allowlist_blocks_unlisted_endpoint(owner, monkeypatch):
    monkeypatch.setenv("MCP_FORWARD_ALLOWED_HOSTS", "other.internal")
    with pytest.raises(fwd.ForwardError) as exc:
        asyncio.run(fwd.forward_tool_call(owner, server_id=7, tool="t", arguments={}))
    assert exc.value.reason == "host_not_allowed"


# ---------- 内部端点 ----------

class _FakeSession:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    async def call_tool(self, tool, arguments=None):
        self.calls.append((tool, arguments))
        return self.payload


class _FakeConn:
    alive = True

    def __init__(self, payload):
        self.session = _FakeSession(payload)


class _Payload:
    def __init__(self, data):
        self.data = data

    def model_dump(self):
        return self.data


def _client():
    app = FastAPI()
    app.include_router(internal.router)
    return TestClient(app)


def test_internal_endpoint_requires_token(owner):
    client = _client()
    resp = client.post("/api/internal/mcp/forward", json={"server_id": 1, "tool": "t"},
                       headers={"X-MCP-Forward-Token": "wrong"})
    assert resp.status_code == 401

    resp = client.post("/api/internal/mcp/forward", json={"server_id": 1, "tool": "t"})
    assert resp.status_code == 401, "缺 token 也必须拒绝，不能放行"


def test_internal_endpoint_503_when_disabled(monkeypatch):
    monkeypatch.delenv("MCP_FORWARD_ENABLED", raising=False)
    client = _client()
    resp = client.post("/api/internal/mcp/forward", json={"server_id": 1, "tool": "t"},
                       headers={"X-MCP-Forward-Token": "x"})
    assert resp.status_code == 503


def test_internal_endpoint_refuses_when_server_not_local(owner, monkeypatch):
    monkeypatch.setattr(proxy_mod.mcp_manager, "has_local_connection", lambda sid: False)
    client = _client()
    resp = client.post("/api/internal/mcp/forward", json={"server_id": 42, "tool": "t"},
                       headers={"X-MCP-Forward-Token": "shared-token"})
    assert resp.status_code == 409
    assert resp.json()["detail"] == "mcp_server_not_local", "不做二次转发，防环"


def test_internal_endpoint_executes_local_connection(owner, monkeypatch):
    conn = _FakeConn(_Payload({"content": [{"type": "text", "text": "local"}]}))
    monkeypatch.setattr(proxy_mod.mcp_manager, "has_local_connection", lambda sid: True)
    monkeypatch.setattr(proxy_mod.mcp_manager, "get_connection", lambda sid: conn)

    client = _client()
    resp = client.post("/api/internal/mcp/forward",
                       json={"server_id": 42, "tool": "search", "arguments": {"q": "hi"}},
                       headers={"X-MCP-Forward-Token": "shared-token"})
    assert resp.status_code == 200
    assert resp.json()["result"]["content"][0]["text"] == "local"
    assert conn.session.calls == [("search", {"q": "hi"})]


def test_internal_endpoint_rejects_excess_hops(owner, monkeypatch):
    monkeypatch.setattr(proxy_mod.mcp_manager, "has_local_connection", lambda sid: True)
    client = _client()
    resp = client.post("/api/internal/mcp/forward",
                       json={"server_id": 1, "tool": "t", "hops": 5},
                       headers={"X-MCP-Forward-Token": "shared-token"})
    assert resp.status_code == 409
    assert resp.json()["detail"] == "forward_hop_limit"


# ---------- 代理层 ----------

def _proxy_off_local(monkeypatch, endpoint):
    async def fake_route(server_id):
        class D:
            known = True
            owner_endpoint = endpoint
        return D()

    async def no_metric(*a, **kw):
        return None

    monkeypatch.setattr(proxy_mod.mcp_manager, "get_connection", lambda sid: None)
    monkeypatch.setattr(proxy_mod, "resolve_route", fake_route)
    monkeypatch.setattr(proxy_mod, "record_metric", no_metric)


def test_proxy_forwards_when_enabled(owner, monkeypatch):
    _proxy_off_local(monkeypatch, owner)
    result = asyncio.run(ToolProxy(db=None, tenant_id="t1")._invoke_once(7, "search", {"q": "x"}, "u1"))
    assert result["content"][0]["text"] == "remote-result"


def test_proxy_keeps_409_when_forward_disabled(owner, monkeypatch):
    monkeypatch.delenv("MCP_FORWARD_ENABLED", raising=False)
    _proxy_off_local(monkeypatch, owner)
    with pytest.raises(McpServerOnOtherReplica) as exc:
        asyncio.run(ToolProxy(db=None, tenant_id="t1")._invoke_once(7, "search", {}, "u1"))
    assert exc.value.owner_endpoint == owner


def test_proxy_falls_back_to_409_when_forward_fails(owner, monkeypatch):
    _Owner.status = 500
    _proxy_off_local(monkeypatch, owner)
    with pytest.raises(McpServerOnOtherReplica):
        asyncio.run(ToolProxy(db=None, tenant_id="t1")._invoke_once(7, "search", {}, "u1"))


# ---------- 列工具也要能转发 ----------
# 任务执行前必然先 list_tools，不转发的话"带转发也跑不通任务"，这是双副本联调时才暴露的缺口。

def test_forward_list_tools_uses_list_op(owner):
    result = asyncio.run(fwd.forward_list_tools(owner, server_id=7))
    assert _Owner.last["body"]["op"] == "list"
    assert isinstance(result, list)


def test_internal_endpoint_serves_list_op(owner, monkeypatch):
    from slm_mcp_flow.mcp_gateway import tool_proxy as mod

    class _Tool:
        name = "echo"
        description = "回显"
        input_schema = {"type": "object"}

    class _Listed:
        tools = [_Tool()]

    class _Session:
        async def list_tools(self):
            return _Listed()

    class _Conn:
        alive = True
        session = _Session()

    monkeypatch.setattr(mod.mcp_manager, "has_local_connection", lambda sid: True)
    monkeypatch.setattr(mod.mcp_manager, "get_connection", lambda sid: _Conn())
    client = _client()
    resp = client.post("/api/internal/mcp/forward",
                       json={"server_id": 42, "op": "list"},
                       headers={"X-MCP-Forward-Token": "shared-token"})
    assert resp.status_code == 200
    assert resp.json()["result"][0]["name"] == "echo"


def test_proxy_list_tools_forwards_when_enabled(owner, monkeypatch):
    _proxy_off_local(monkeypatch, owner)
    tools = asyncio.run(ToolProxy(db=None, tenant_id="t1").list_tools(7))
    assert isinstance(tools, list)
    assert _Owner.last["body"]["op"] == "list"


def test_proxy_list_tools_keeps_409_when_disabled(owner, monkeypatch):
    monkeypatch.delenv("MCP_FORWARD_ENABLED", raising=False)
    _proxy_off_local(monkeypatch, owner)
    with pytest.raises(McpServerOnOtherReplica):
        asyncio.run(ToolProxy(db=None, tenant_id="t1").list_tools(7))