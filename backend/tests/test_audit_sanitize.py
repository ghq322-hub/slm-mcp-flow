# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""审计写入点桩测试：工具调用与 OIDC 登录落库前，payload/error 必须已脱敏。

纯函数级掩码见 test_sanitize.py；这里锁定两条真实写入路径
（``ToolProxy._write_audit`` 与 ``auth._write_audit``）在落库时调用了脱敏。
"""
from slm_mcp_flow.api import auth as auth_api
from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy
from slm_mcp_flow.security.sso import SSOIdentity


class FakeSession:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        pass


def test_tool_call_audit_masks_payload_and_error():
    db = FakeSession()
    proxy = ToolProxy(db, tenant_id="t1")
    payload = {"arguments": {"token": "leaked-jwt", "contact": "13812345678"}}
    proxy._write_audit(
        "mcp_tool_call", 1, "calc", "u1", "error", payload,
        error="调用失败 13998765432",
    )
    entry = db.added[0]
    assert entry.payload["arguments"]["token"] == "***redacted***"
    assert "138****5678" in entry.payload["arguments"]["contact"]
    assert entry.error == "调用失败 139****5432"


def test_oidc_login_audit_masks_error_text():
    db = FakeSession()
    identity = SSOIdentity(
        sub="sub-1", username="alice", name="Alice", tenant="t1", roles=["editor"]
    )
    auth_api._write_audit(db, "error", identity, "登录失败 13711112222")
    entry = db.added[0]
    assert entry.tenant_id == "t1"
    assert entry.error == "登录失败 137****2222"
    assert entry.payload["username"] == "alice"
