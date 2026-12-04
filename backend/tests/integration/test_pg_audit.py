# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""真实 PostgreSQL 审计落库集成测试。

验证工具调用审计记录真正写入数据库，且落库前完成敏感键脱敏与 PII 掩码；
查询按租户过滤可回读到本条记录。
"""
import pytest

from slm_mcp_flow.db.models import AuditLog
from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy

pytestmark = pytest.mark.integration


def test_audit_record_persisted_with_redaction(db_session):
    proxy = ToolProxy(db_session, tenant_id="audit-t")
    proxy._write_audit(
        "mcp_tool_call",
        1,
        "calc",
        "u1",
        "error",
        {"arguments": {"token": "leaked-jwt", "contact": "13812345678"}},
        error="调用失败 13998765432",
    )

    rows = (
        db_session.query(AuditLog)
        .filter(AuditLog.tenant_id == "audit-t")
        .all()
    )
    assert len(rows) == 1
    entry = rows[0]
    assert entry.payload["arguments"]["token"] == "***redacted***"
    assert "138****5678" in entry.payload["arguments"]["contact"]
    assert entry.error == "调用失败 139****5432"
    assert entry.kind == "mcp_tool_call"
    assert entry.status == "error"


def test_audit_log_isolated_by_tenant(db_session):
    ToolProxy(db_session, tenant_id="audit-a")._write_audit(
        "oidc_login", 1, None, "ua", "success", {"username": "a"}
    )
    ToolProxy(db_session, tenant_id="audit-b")._write_audit(
        "oidc_login", 1, None, "ub", "success", {"username": "b"}
    )

    b_rows = (
        db_session.query(AuditLog)
        .filter(AuditLog.tenant_id == "audit-b")
        .all()
    )
    assert [r.payload["username"] for r in b_rows] == ["b"]
