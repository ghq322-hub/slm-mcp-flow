# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""真实 PostgreSQL 工作流模板生命周期集成测试。

验证草稿 → 发布 → 归档状态流转真正落库，且工作流按租户隔离不可互见。
"""
from datetime import datetime

import pytest

from slm_mcp_flow.api.workflows import _next_version
from slm_mcp_flow.db.models import WorkflowTemplate

pytestmark = pytest.mark.integration


def _make(db, tenant, name, version, status):
    wf = WorkflowTemplate(
        tenant_id=tenant,
        name=name,
        definition={"nodes": [], "edges": []},
        version=version,
        status=status,
        gray_percent=0,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return wf


def test_publish_and_archive_lifecycle_persisted(db_session):
    wf = _make(db_session, "wf-t", "bot", 1, "draft")

    wf.status = "published"
    wf.gray_percent = 30
    wf.published_at = datetime.now()
    db_session.commit()

    fresh = db_session.get(WorkflowTemplate, wf.id)
    assert fresh.status == "published"
    assert fresh.gray_percent == 30
    assert fresh.published_at is not None

    wf.status = "archived"
    wf.gray_percent = 0
    db_session.commit()
    assert db_session.get(WorkflowTemplate, wf.id).status == "archived"


def test_version_increments_per_tenant_and_name(db_session):
    assert _next_version(db_session, "wf-v", "bot") == 1
    _make(db_session, "wf-v", "bot", 1, "draft")
    assert _next_version(db_session, "wf-v", "bot") == 2


def test_workflow_isolation_by_tenant(db_session):
    _make(db_session, "wf-a", "bot-a", 1, "draft")
    _make(db_session, "wf-b", "bot-b", 1, "draft")

    b_rows = (
        db_session.query(WorkflowTemplate)
        .filter(WorkflowTemplate.tenant_id == "wf-b")
        .all()
    )
    assert [w.name for w in b_rows] == ["bot-b"]
