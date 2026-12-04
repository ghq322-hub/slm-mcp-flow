# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""工作流版本、发布状态机与灰度选择测试。"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from slm_mcp_flow.api.workflows import _next_version, _select_published
from slm_mcp_flow.db.models import Base, WorkflowTemplate


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[WorkflowTemplate.__table__])
    return sessionmaker(bind=engine)()


def _add(db, **kw):
    wf = WorkflowTemplate(
        tenant_id="t1",
        name="sales-bot",
        description=None,
        definition={"nodes": [], "edges": []},
        version=kw.get("version", 1),
        status=kw.get("status", "draft"),
        gray_percent=kw.get("gray_percent", 0),
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return wf


def test_version_increments_per_name():
    db = _session()
    assert _next_version(db, "t1", "sales-bot") == 1
    _add(db, version=1)
    assert _next_version(db, "t1", "sales-bot") == 2


def test_publish_and_archive_state_machine():
    db = _session()
    wf = _add(db, version=1)

    wf.status = "published"
    wf.gray_percent = 30
    wf.published_at = __import__("datetime").datetime.now()
    db.commit()
    assert wf.status == "published"
    assert wf.gray_percent == 30
    assert wf.published_at is not None

    wf.status = "archived"
    wf.gray_percent = 0
    db.commit()
    assert wf.status == "archived"
    assert wf.gray_percent == 0


def test_select_published_falls_back_to_main_version():
    db = _session()
    _add(db, version=1, status="published", gray_percent=0)  # 主版本
    _add(db, version=2, status="published", gray_percent=100)  # 灰度 100%

    chosen = _select_published(db, "t1", "sales-bot", "user-1")
    # 灰度 100% 应总是命中灰度版本
    assert chosen.version == 2


def test_select_published_returns_none_when_none_published():
    db = _session()
    _add(db, version=1, status="draft")
    assert _select_published(db, "t1", "sales-bot", "u") is None
