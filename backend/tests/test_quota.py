# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""租户配额覆盖优先级测试。"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from slm_mcp_flow.agent_runtime.quota import resolve_limits
from slm_mcp_flow.db.models import Base, TenantQuota


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[TenantQuota.__table__])
    return sessionmaker(bind=engine)()


def test_inherit_global_when_no_override():
    db = _session()
    limits = resolve_limits(db, "t-no")
    assert limits["daily_calls"] == -1
    assert limits["daily_tokens"] == -1
    assert limits["rate_per_minute"] == -1


def test_override_partial_fields_keep_inheritance():
    db = _session()
    db.add(TenantQuota(tenant_id="t1", daily_calls=100, daily_tokens=None, rate_per_minute=None))
    db.commit()

    limits = resolve_limits(db, "t1")
    assert limits["daily_calls"] == 100
    # 未覆盖字段继承全局默认 -1
    assert limits["daily_tokens"] == -1
    assert limits["rate_per_minute"] == -1


def test_resolve_limits_without_db_falls_back_to_global():
    limits = resolve_limits(None, "t-x")
    assert limits["daily_calls"] == -1
