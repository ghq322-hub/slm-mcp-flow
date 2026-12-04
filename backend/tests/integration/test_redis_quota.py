# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""真实 Redis 配额与限流集成测试。

覆盖计划 1.4.2：每日调用配额耗尽返回 429；滑动窗口限流超限返回 429；
配额余量按已用量正确计算。计数状态落在 Redis，用例间由夹具清空隔离。
"""
import pytest
from fastapi import HTTPException

from slm_mcp_flow.agent_runtime.quota import check_and_consume, get_quota
from slm_mcp_flow.db.models import TenantQuota

pytestmark = pytest.mark.integration


async def test_daily_call_quota_exceeded_returns_429(db_session, redis_client):
    db_session.add(
        TenantQuota(tenant_id="quota-daily", daily_calls=1, daily_tokens=None, rate_per_minute=-1)
    )
    db_session.commit()

    await check_and_consume("quota-daily", db_session)  # 首次放行
    with pytest.raises(HTTPException) as exc:
        await check_and_consume("quota-daily", db_session)
    assert exc.value.status_code == 429
    assert "daily call quota" in exc.value.detail


async def test_rate_limit_window_exceeded_returns_429(db_session, redis_client):
    db_session.add(
        TenantQuota(tenant_id="quota-rate", daily_calls=-1, daily_tokens=None, rate_per_minute=1)
    )
    db_session.commit()

    await check_and_consume("quota-rate", db_session)  # 窗口内首次放行
    with pytest.raises(HTTPException) as exc:
        await check_and_consume("quota-rate", db_session)
    assert exc.value.status_code == 429
    assert "rate limit" in exc.value.detail


async def test_quota_remaining_reflects_usage(db_session, redis_client):
    db_session.add(
        TenantQuota(tenant_id="quota-remain", daily_calls=3, daily_tokens=None, rate_per_minute=-1)
    )
    db_session.commit()

    await check_and_consume("quota-remain", db_session)
    quota = await get_quota("quota-remain", db_session)
    assert quota["used"]["calls"] == 1
    assert quota["remaining"]["calls"] == 2
