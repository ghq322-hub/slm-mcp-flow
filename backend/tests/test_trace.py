# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the License for the specific language governing permissions and
# limitations under the License.
"""请求追踪中间件测试：复用/生成追踪 ID、写回响应头、上下文不串。"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from slm_mcp_flow.utils.trace import (
    REQUEST_ID_HEADER,
    SecurityHeadersMiddleware,
    TraceMiddleware,
    clear_request_context,
    sanitize_request_id,
)


@pytest.fixture()
def client():
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(TraceMiddleware)

    @app.get("/ping")
    def ping():
        return {"ok": True}

    return TestClient(app)


def test_sanitize_accepts_valid_incoming_id():
    assert sanitize_request_id("abc12345-def") == "abc12345-def"


def test_sanitize_rejects_too_short_or_illegal():
    for bad in ["short", "a" * 65, "bad id with space", "中文追踪", ""]:
        value = sanitize_request_id(bad)
        assert value != bad
        assert len(value) == 32  # 兜底生成的 uuid4 hex


def test_response_contains_request_id_header(client):
    resp = client.get("/ping")
    assert resp.status_code == 200
    assert len(resp.headers[REQUEST_ID_HEADER]) == 32


def test_incoming_request_id_is_reused(client):
    resp = client.get("/ping", headers={REQUEST_ID_HEADER: "client-trace-0001"})
    assert resp.headers[REQUEST_ID_HEADER] == "client-trace-0001"


def test_security_headers_present(client):
    resp = client.get("/ping")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "no-referrer"


def test_context_cleared_after_request(client):
    from structlog.contextvars import get_contextvars

    clear_request_context()
    client.get("/ping")
    assert get_contextvars() == {}