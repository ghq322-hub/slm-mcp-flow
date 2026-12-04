# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import asyncio

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from slm_mcp_flow.agent_runtime import metrics
from slm_mcp_flow.db.models import AlertRecord, ToolMetric, Base


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[ToolMetric.__table__, AlertRecord.__table__])
    return sessionmaker(bind=engine)()


class _BrokenRedis:
    """单元测试占位：所有 Redis 操作抛错，强制 metrics 走进程内兜底字典。

    避免真实 Redis 中的失败计数/活跃告警键跨用例残留，保证单元测试与中间件无关。
    """

    async def incr(self, *a, **k):
        raise RuntimeError("unit test: redis unavailable")

    async def get(self, *a, **k):
        raise RuntimeError("unit test: redis unavailable")

    async def set(self, *a, **k):
        raise RuntimeError("unit test: redis unavailable")

    async def delete(self, *a, **k):
        raise RuntimeError("unit test: redis unavailable")

    async def expire(self, *a, **k):
        raise RuntimeError("unit test: redis unavailable")


def _reset_state():
    metrics.redis_client = _BrokenRedis()
    metrics._local_consecutive.clear()
    metrics._local_active.clear()


def _record(db, *args):
    asyncio.run(metrics.record_metric(db, *args))


def test_aggregate_alert_only_after_threshold_and_deduplicates():
    _reset_state()
    db = _session()

    for i in range(2):  # 未达阈值：不产生告警
        _record(db, "t1", 1, "calc", 10, "error", "boom")
    assert db.query(AlertRecord).count() == 0

    _record(db, "t1", 1, "calc", 10, "error", "boom")  # 第 3 次达阈值
    alerts = db.query(AlertRecord).all()
    assert len(alerts) == 1
    assert "连续失败 3 次" in alerts[0].message

    _record(db, "t1", 1, "calc", 10, "error", "boom")  # 第 4 次：不新增
    assert db.query(AlertRecord).count() == 1
    assert "连续失败 4 次" in db.query(AlertRecord).one().message


def test_success_resets_consecutive_count():
    _reset_state()
    db = _session()

    _record(db, "t1", 1, "calc", 10, "error", "boom")
    _record(db, "t1", 1, "calc", 10, "error", "boom")
    _record(db, "t1", 1, "calc", 5, "success")  # 成功清零
    _record(db, "t1", 1, "calc", 10, "error", "boom")
    _record(db, "t1", 1, "calc", 10, "error", "boom")
    assert db.query(AlertRecord).count() == 0  # 重新计数，未达 3 次
