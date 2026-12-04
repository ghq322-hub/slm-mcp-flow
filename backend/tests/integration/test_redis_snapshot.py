# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""真实 Redis 任务快照集成测试。

覆盖计划 1.4.2：快照写入 Redis 后可还原；按 task_id 恢复时复用历史消息并追加
新提问；无快照时初始化新状态；未命中返回 None。
"""
import pytest

from slm_mcp_flow.agent_runtime.graph_builder import load_or_init_state
from slm_mcp_flow.agent_runtime.state_snapshot import (
    del_snapshot,
    load_snapshot,
    save_snapshot,
)

pytestmark = pytest.mark.integration


async def test_save_and_load_snapshot(redis_client):
    state = {
        "task_id": "task-snap-1",
        "messages": [{"role": "human", "content": "你好"}],
        "mcp_server_id": 1,
        "user_id": "u1",
        "tenant_id": "snap-t",
        "tool_loop_count": 2,
    }
    await save_snapshot("task-snap-1", state)

    loaded = await load_snapshot("task-snap-1")
    assert loaded == state
    await del_snapshot("task-snap-1")


async def test_load_or_init_reuses_snapshot_and_appends_message(redis_client):
    await save_snapshot(
        "task-resume",
        {
            "task_id": "task-resume",
            "messages": [{"role": "human", "content": "第一轮"}, {"role": "ai", "content": "答复一"}],
            "mcp_server_id": 3,
            "user_id": "u1",
            "tenant_id": "snap-t",
            "tool_loop_count": 4,
        },
    )

    state = await load_or_init_state("task-resume", "第二轮提问", 3, "u1", "snap-t")
    assert state["task_id"] == "task-resume"
    assert state["tenant_id"] == "snap-t"
    assert state["tool_loop_count"] == 0
    assert state["messages"][-1] == {"role": "human", "content": "第二轮提问"}
    assert len(state["messages"]) == 3


async def test_load_or_init_creates_fresh_state_without_snapshot():
    state = await load_or_init_state(None, "全新任务", 2, "u2", "fresh-t")
    assert state["task_id"]
    assert state["messages"] == [{"role": "human", "content": "全新任务"}]
    assert state["tenant_id"] == "fresh-t"
    assert state["tool_loop_count"] == 0


async def test_load_snapshot_missing_returns_none(redis_client):
    assert await load_snapshot("task-does-not-exist") is None
