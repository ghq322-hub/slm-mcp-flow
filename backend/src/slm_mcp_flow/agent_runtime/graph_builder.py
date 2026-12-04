# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import json
import uuid
from typing import Any, Dict, List, Optional, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from slm_mcp_flow.agent_runtime.billing import calc_cost
from slm_mcp_flow.agent_runtime.memory import search_memory
from slm_mcp_flow.agent_runtime.quota import add_tokens
from slm_mcp_flow.agent_runtime.state_snapshot import load_snapshot, save_snapshot
from slm_mcp_flow.config import settings
from slm_mcp_flow.db.models import UsageRecord
from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy

MAX_TOOL_LOOPS = 6


def _normalize_tool_args(args: Dict[str, Any]) -> Dict[str, Any]:
    """归一化模型实参。部分模型（或自由形参绑定）会把全部实参整体包进一个
    ``kwargs`` 信封，形如 ``{"kwargs": {"text": "..."}}``；这里解包一层，
    还原为工具 schema 期望的顶层参数。"""
    if isinstance(args, dict) and len(args) == 1:
        inner = args.get("kwargs")
        if isinstance(inner, dict):
            return inner
    return args


class AgentState(TypedDict):
    task_id: str
    messages: List[Dict[str, Any]]
    mcp_server_id: int
    user_id: Optional[str]
    tenant_id: str
    tool_loop_count: int


def _to_lc_message(m: Dict[str, Any]):
    role = m.get("role")
    if role == "human":
        return HumanMessage(content=m.get("content", ""))
    if role == "system":
        return SystemMessage(content=m.get("content", ""))
    if role == "tool":
        return ToolMessage(
            content=m.get("content", ""),
            tool_call_id=m.get("tool_call_id", ""),
            name=m.get("name", ""),
        )
    return AIMessage(content=m.get("content", ""), tool_calls=m.get("tool_calls") or [])


def _from_lc_message(msg: AIMessage) -> Dict[str, Any]:
    out: Dict[str, Any] = {"role": "ai", "content": msg.content or ""}
    if getattr(msg, "tool_calls", None):
        out["tool_calls"] = [
            {"id": tc.get("id"), "name": tc.get("name"), "args": tc.get("args", {})}
            for tc in msg.tool_calls
        ]
    return out


def build_mcp_tool(
    proxy: ToolProxy,
    server_id: int,
    user_id: Optional[str],
    tool_name: str,
    description: str,
    schema: Dict[str, Any],
) -> StructuredTool:
    async def _run(**kwargs: Any) -> Dict[str, Any]:
        return await proxy.call_tool(server_id, tool_name, kwargs, user_id)

    return StructuredTool.from_function(
        coroutine=_run,
        name=tool_name,
        description=description,
    )


def build_graph(
    db: Session,
    server_id: int,
    user_id: Optional[str],
    tenant: str,
    tools: List[StructuredTool],
):
    llm = ChatOpenAI(
        base_url=settings.OPENAI_BASE_URL,
        api_key=settings.OPENAI_API_KEY,
        model=settings.MODEL_NAME,
    )
    if tools:
        llm = llm.bind_tools(tools)
    proxy = ToolProxy(db, tenant_id=tenant)

    async def recall_memory_node(state: AgentState) -> Dict[str, Any]:
        last_user = next(
            (m.get("content", "") for m in reversed(state["messages"]) if m.get("role") == "human"),
            "",
        )
        if not last_user:
            return {"messages": state["messages"]}
        hits = await search_memory(last_user, top_k=3)
        if hits:
            block = "\n".join(f"- {h.get('text', '')}" for h in hits)
            sys_msg = {"role": "system", "content": f"【历史相关记忆】\n{block}"}
            return {"messages": [sys_msg, *state["messages"]]}
        return {"messages": state["messages"]}

    async def llm_node(state: AgentState) -> Dict[str, Any]:
        lc_msgs = [_to_lc_message(m) for m in state["messages"]]
        response = await llm.ainvoke(lc_msgs)

        usage = getattr(response, "usage_metadata", None) or {}
        prompt_tokens = int(usage.get("input_tokens", 0) or 0)
        completion_tokens = int(usage.get("output_tokens", 0) or 0)
        total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens) or 0)
        record = UsageRecord(
            task_id=state["task_id"],
            user_id=state["user_id"],
            tenant_id=state.get("tenant_id", "default"),
            model=settings.MODEL_NAME,
            kind="llm",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost=calc_cost(prompt_tokens, completion_tokens),
        )
        db.add(record)
        db.commit()

        await add_tokens(state.get("tenant_id", "default"), total_tokens)

        return {"messages": [*state["messages"], _from_lc_message(response)]}

    async def tools_node(state: AgentState) -> Dict[str, Any]:
        last = state["messages"][-1]
        tool_msgs: List[Dict[str, Any]] = []
        for tc in last.get("tool_calls") or []:
            name = tc["name"]
            args = _normalize_tool_args(tc.get("args") or {})
            try:
                result = await proxy.call_tool_with_retry(server_id, name, args, user_id)
                content = json.dumps(result, ensure_ascii=False)
            except PermissionError as e:
                content = json.dumps(
                    {"ok": False, "degraded": True, "error": f"permission denied: {e}",
                     "hint": "当前用户无权调用该工具。"},
                    ensure_ascii=False,
                )
            except Exception as e:
                content = json.dumps(
                    {"ok": False, "degraded": True, "error": str(e)},
                    ensure_ascii=False,
                )
            tool_msgs.append(
                {
                    "role": "tool",
                    "content": content,
                    "tool_call_id": tc.get("id", ""),
                    "name": name,
                }
            )
        return {
            "messages": [*state["messages"], *tool_msgs],
            "tool_loop_count": state.get("tool_loop_count", 0) + 1,
        }

    async def save_snapshot_node(state: AgentState) -> Dict[str, Any]:
        await save_snapshot(
            state["task_id"],
            {
                "task_id": state["task_id"],
                "messages": state["messages"],
                "mcp_server_id": state["mcp_server_id"],
                "user_id": state["user_id"],
                "tenant_id": state.get("tenant_id", "default"),
                "tool_loop_count": state.get("tool_loop_count", 0),
            },
        )
        return state

    def route_after_llm(state: AgentState) -> str:
        last = state["messages"][-1]
        if (
            last.get("role") == "ai"
            and last.get("tool_calls")
            and state.get("tool_loop_count", 0) < MAX_TOOL_LOOPS
        ):
            return "tools"
        return "snapshot"

    builder = StateGraph(AgentState)
    builder.add_node("recall_memory", recall_memory_node)
    builder.add_node("llm", llm_node)
    builder.add_node("tools", tools_node)
    builder.add_node("save_snapshot", save_snapshot_node)

    builder.add_edge(START, "recall_memory")
    builder.add_edge("recall_memory", "llm")
    builder.add_conditional_edges(
        "llm", route_after_llm, {"tools": "tools", "snapshot": "save_snapshot"}
    )
    builder.add_edge("tools", "llm")
    builder.add_edge("save_snapshot", END)
    return builder.compile()


async def load_or_init_state(
    task_id: Optional[str],
    user_query: str,
    mcp_server_id: int,
    user_id: Optional[str],
    tenant: str = "default",
) -> AgentState:
    if task_id:
        snap = await load_snapshot(task_id)
        if snap:
            if user_query:
                snap["messages"].append({"role": "human", "content": user_query})
            snap["tool_loop_count"] = 0
            snap.setdefault("tenant_id", tenant)
            return snap
    return {
        "task_id": task_id or str(uuid.uuid4()),
        "messages": [{"role": "human", "content": user_query}],
        "mcp_server_id": mcp_server_id,
        "user_id": user_id,
        "tenant_id": tenant,
        "tool_loop_count": 0,
    }
