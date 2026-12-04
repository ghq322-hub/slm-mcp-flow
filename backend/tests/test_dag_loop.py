# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""loop 节点变量回写与迭代次数暴露测试。"""
import asyncio

from slm_mcp_flow.agent_runtime.dag_engine import _run_node


def _context() -> dict:
    return {
        "question": "",
        "variables": {},
        "messages": [],
        "last_output": "",
        "last_branch": None,
    }


def test_loop_exposes_iteration_and_writes_output_var():
    context = _context()

    async def fake_runner(body, ctx, proxy, llm):
        # 模拟循环体：每轮计数器 +1，输出写入 last_output
        ctx["variables"]["count"] = ctx["variables"].get("count", 0) + 1
        ctx["last_output"] = str(ctx["variables"]["count"])

    node = {
        "type": "loop",
        "data": {
            "config": {
                "definition": {"nodes": [], "edges": []},
                "max_iterations": 5,
                "condition": {"variable": "count", "op": "gt", "value": "2"},
                "output_var": "result",
            }
        },
    }

    result = asyncio.run(_run_node(node, context, None, None, fake_runner))

    assert result["iterations"] == 3  # count 到 3 满足 gt 2 退出
    assert context["variables"]["count"] == 3
    assert context["variables"]["__iteration"] == 3
    # output_var 把最终输出回写到外层变量
    assert context["variables"]["result"] == "3"


def test_loop_respects_max_iterations():
    context = _context()

    async def fake_runner(body, ctx, proxy, llm):
        ctx["variables"]["count"] = ctx["variables"].get("count", 0) + 1
        ctx["last_output"] = "0"  # 永不满足 eq 1

    node = {
        "type": "loop",
        "data": {
            "config": {
                "definition": {"nodes": [], "edges": []},
                "max_iterations": 4,
                "condition": {"variable": "count", "op": "eq", "value": "999"},
            }
        },
    }

    result = asyncio.run(_run_node(node, context, None, None, fake_runner))
    assert result["iterations"] == 4
    assert context["variables"]["__iteration"] == 4
