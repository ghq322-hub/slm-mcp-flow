# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""配额查询的并发行为测试。

背景：`resolve_limits` 走同步 SQLAlchemy Session。如果直接在 async 函数里调用，
慢查询会占住事件循环，几十个并发请求就能把整个进程拖死（压测时实测复现过）。
本测试用「人为变慢的假 Session + 8 路并发」锁住「必须在事件循环外执行」这一行为：
串行执行约 8×delay，移到线程池后应接近 1×delay。
"""
import asyncio
import time

from slm_mcp_flow.agent_runtime.quota import _resolve_limits

_DELAY = 0.2
_CONCURRENCY = 8


class _SlowSession:
    """最小的 Session 替身：query().filter().first() 链路 + 固定延迟。"""

    def query(self, *_args, **_kwargs):
        return self

    def filter(self, *_args, **_kwargs):
        return self

    def first(self):
        time.sleep(_DELAY)
        return None


def test_resolve_limits_offloads_blocking_db_call():
    db = _SlowSession()

    async def run():
        started = time.perf_counter()
        await asyncio.gather(*[_resolve_limits(db, "t1") for _ in range(_CONCURRENCY)])
        return time.perf_counter() - started

    elapsed = asyncio.run(run())
    # 串行下限是 8 × 0.2s = 1.6s；并行应远低于此（留足 CI 抖动余量）
    assert elapsed < 1.0, f"resolve_limits 疑似在事件循环内串行执行，耗时 {elapsed:.2f}s"


def test_resolve_limits_without_db_returns_global_defaults():
    async def run():
        return await _resolve_limits(None, "t-none")

    limits = asyncio.run(run())
    assert limits["daily_calls"] == -1
    assert limits["daily_tokens"] == -1
    assert limits["rate_per_minute"] == -1