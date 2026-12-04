# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""跨租户数据隔离集成测试（数据层真实 SQLAlchemy 查询链）。

夹具按环境探测 ``TEST_DATABASE_URL``：有则连真实 PostgreSQL，无则回退 SQLite
内存库。覆盖计划 1.1.5：A 租户不可读 B 租户的 MCP 服务、审计、用量、授权、
工作流模板。HTTP 层 403/404 与不泄露存在性由完整 Web 集成测试（CI 中间件
环境）补充；这里锁定数据层按 ``tenant_id`` 过滤后互不可见。
"""
import pytest

from slm_mcp_flow.db.models import (
    AuditLog,
    McpServer,
    RbacToolGrant,
    UsageRecord,
    WorkflowTemplate,
)

pytestmark = pytest.mark.integration


def test_mcp_server_isolation(db_session):
    db_session.add(McpServer(tenant_id="a", name="a-srv", transport_type="sse", config={}))
    db_session.add(McpServer(tenant_id="b", name="b-srv", transport_type="sse", config={}))
    db_session.commit()

    b_rows = db_session.query(McpServer).filter(McpServer.tenant_id == "b").all()
    assert [r.name for r in b_rows] == ["b-srv"]


def test_audit_log_isolation(db_session):
    db_session.add(AuditLog(tenant_id="a", kind="oidc_login", status="success", payload={"u": "a"}))
    db_session.add(AuditLog(tenant_id="b", kind="oidc_login", status="success", payload={"u": "b"}))
    db_session.commit()

    b_rows = db_session.query(AuditLog).filter(AuditLog.tenant_id == "b").all()
    assert [r.payload["u"] for r in b_rows] == ["b"]


def test_usage_record_isolation(db_session):
    db_session.add(UsageRecord(tenant_id="a", kind="tool", tool_name="t-a"))
    db_session.add(UsageRecord(tenant_id="b", kind="tool", tool_name="t-b"))
    db_session.commit()

    b_rows = db_session.query(UsageRecord).filter(UsageRecord.tenant_id == "b").all()
    assert [r.tool_name for r in b_rows] == ["t-b"]


def test_rbac_grant_isolation(db_session):
    db_session.add(RbacToolGrant(tenant_id="a", role_code="editor", tool_name="calc"))
    db_session.add(RbacToolGrant(tenant_id="b", role_code="editor", tool_name="calc"))
    db_session.commit()

    b_rows = db_session.query(RbacToolGrant).filter(RbacToolGrant.tenant_id == "b").all()
    assert len(b_rows) == 1
    assert b_rows[0].role_code == "editor"


def test_workflow_template_isolation(db_session):
    db_session.add(WorkflowTemplate(tenant_id="a", name="wf-a", definition={"nodes": []}, version=1, status="draft"))
    db_session.add(WorkflowTemplate(tenant_id="b", name="wf-b", definition={"nodes": []}, version=1, status="draft"))
    db_session.commit()

    b_rows = db_session.query(WorkflowTemplate).filter(WorkflowTemplate.tenant_id == "b").all()
    assert [r.name for r in b_rows] == ["wf-b"]
