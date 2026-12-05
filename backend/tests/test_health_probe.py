# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""就绪探针的降级与超时行为测试。

真实故障演练里踩到过：中间件"半死"（TCP 连得上但不回包）时，探针里的同步调用把
事件循环卡住，连 /health/live 都超时。这里锁住两条行为：
1. 任一依赖超时 → 整体 503，但耗时应接近探针超时值，而不是被拖长；
2. 依赖正常 → 200。
"""
import asyncio
import time

from slm_mcp_flow.api import health
from slm_mcp_flow.config import settings


def _patch_ok(monkeypatch):
    monkeypatch.setattr(health, "_check_db", lambda: "ok")
    monkeypatch.setattr(health, "_check_qdrant", lambda: "ok")

    async def _redis_ok():
        return "ok"

    monkeypatch.setattr(health, "_check_redis", _redis_ok)


def test_ready_returns_200_when_all_deps_ok(monkeypatch):
    _patch_ok(monkeypatch)
    resp = asyncio.run(health.ready())
    assert resp.status_code == 200


def test_ready_times_out_without_blocking(monkeypatch):
    monkeypatch.setattr(settings, "HEALTH_PROBE_TIMEOUT", 0.2)

    def _slow_db():
        time.sleep(1.5)  # 模拟中间件无响应
        return "ok"

    monkeypatch.setattr(health, "_check_db", _slow_db)
    monkeypatch.setattr(health, "_check_qdrant", lambda: "ok")

    async def _redis_ok():
        return "ok"

    monkeypatch.setattr(health, "_check_redis", _redis_ok)

    async def run():
        started = time.perf_counter()
        resp = await health.ready()
        # 注意：必须在协程内计时。asyncio.run 退出时会等待默认线程池里的
        # 阻塞线程结束，放在外面计时会把清理时间算进来。
        return resp, time.perf_counter() - started

    resp, elapsed = asyncio.run(run())

    assert resp.status_code == 503
    assert "timeout" in resp.body.decode()
    # 硬超时兜底：远小于慢调用的 1.5s
    assert elapsed < 0.8, f"探针未按超时返回，耗时 {elapsed:.2f}s"