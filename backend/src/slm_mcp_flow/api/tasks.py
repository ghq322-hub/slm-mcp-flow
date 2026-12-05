# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from slm_mcp_flow.agent_runtime.graph_builder import (
    build_graph,
    build_mcp_tool,
    load_or_init_state,
)
from slm_mcp_flow.agent_runtime.memory import add_memory
from slm_mcp_flow.agent_runtime.quota import check_and_consume
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.db.tenant import get_tenant_id
from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy
from slm_mcp_flow.security.auth import ANONYMOUS_USER, get_current_user
from slm_mcp_flow.utils.trace import bind_task_id

router = APIRouter(prefix="/tasks")


class TaskStart(BaseModel):
    user_query: str = Field(..., min_length=1)
    mcp_server_id: int
    task_id: Optional[str] = None
    user_id: Optional[str] = None


@router.post("/run")
async def run_task(
    body: TaskStart,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    # 身份优先级：会话登录用户 > 请求头 X-User-Id > 请求体 user_id
    # 匿名模式（未接 OIDC）下 current_user 是占位身份，不能拿它顶掉真实传入的 user_id，
    # 否则所有匿名部署的任务都会记成同一个 "anonymous"，用量/审计无法按人归集。
    session_user = current_user.get("username") or current_user.get("sub")
    if session_user == ANONYMOUS_USER["username"]:
        session_user = None
    user_id = session_user or request.headers.get("X-User-Id") or body.user_id
    tenant = get_tenant_id(request)
    # 任务维度追踪：日志按 task_id 可把一次任务从入口到结束串起来
    bind_task_id(body.task_id)
    await check_and_consume(tenant, db)
    proxy = ToolProxy(db, tenant_id=tenant)
    try:
        raw_tools = await proxy.list_tools(body.mcp_server_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"MCP server unavailable: {e}")

    tools = [
        build_mcp_tool(
            proxy,
            body.mcp_server_id,
            user_id,
            t["name"],
            t["description"],
            t["inputSchema"],
        )
        for t in raw_tools
    ]

    state = await load_or_init_state(
        body.task_id, body.user_query, body.mcp_server_id, user_id, tenant
    )
    graph = build_graph(db, body.mcp_server_id, user_id, tenant, tools)
    last_state = state

    async def stream():
        try:
            async for event in graph.astream(state, stream_mode="values"):
                last_state = event
                yield f"data: {json.dumps({'type': 'state', 'state': event}, ensure_ascii=False, default=str)}\n\n"
            last_ai = next(
                (m for m in reversed(last_state["messages"]) if m.get("role") == "ai"),
                None,
            )
            if last_ai:
                await add_memory(
                    last_ai.get("content", ""),
                    {"user_id": user_id, "tenant_id": tenant, "task_id": last_state["task_id"]},
                )
            yield f"data: {json.dumps({'type': 'done', 'task_id': last_state['task_id']}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.get("/{task_id}/resume")
async def resume_task(task_id: str, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    snap = await load_or_init_state(task_id, "", 0, None, tenant)
    if not snap.get("messages"):
        raise HTTPException(status_code=404, detail="snapshot not found")
    return snap
