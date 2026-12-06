# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""副本间内部调用端点（不带用户会话鉴权，靠共享 token）。

这个端点只做一件事：在本副本执行一次**本副本确实持有连接**的工具调用。
它不是公开 API，不应暴露给集群外；K8s 里请配合 NetworkPolicy 只允许副本之间访问。

为什么不复用用户会话中间件
--------------------------
转发方已经完成过一次鉴权（白名单/RBAC 在发起侧就校验过），内部再走一遍用户态鉴权需要
传递用户凭据，等于把用户 token 复制到每个副本的日志/内存里。这里改用集群级共享 token，
并在审计里记录发起方用户 id 与 request_id，归属仍然可追溯。
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from slm_mcp_flow.config import settings
from slm_mcp_flow.mcp_gateway.forward import HEADER_HOPS, HEADER_TOKEN, forward_config, token_matches
from slm_mcp_flow.mcp_gateway.manager import mcp_manager
from slm_mcp_flow.utils.logger import logger

router = APIRouter(prefix="/api/internal", tags=["internal"])


class ForwardIn(BaseModel):
    server_id: int
    op: str = "call"
    tool: str = ""
    arguments: Dict[str, Any] = Field(default_factory=dict)
    user_id: Optional[str] = None
    request_id: Optional[str] = None
    hops: int = 1


@router.post("/mcp/forward")
async def forward_tool_call(body: ForwardIn, request: Request):
    cfg = forward_config()
    if not cfg.enabled:
        # 功能关闭时明确说"没开"，而不是 404 让人以为版本不对
        return JSONResponse(status_code=503, content={"detail": "forwarding disabled"})

    if not token_matches(cfg.token, request.headers.get(HEADER_TOKEN)):
        logger.warning("mcp_forward_unauthorized", server_id=body.server_id, tool=body.tool)
        return JSONResponse(status_code=401, content={"detail": "invalid forward token"})

    if body.hops > cfg.max_hops:
        # 不做二次转发：多跳只会在副本之间打转，最终把延迟放大成超时
        return JSONResponse(
            status_code=409,
            content={"detail": "forward_hop_limit", "hops": body.hops, "max": cfg.max_hops},
        )

    if not mcp_manager.has_local_connection(body.server_id):
        # 说明归属注册表过期或目标副本已摘除；发起方据此回退到 409 + 归属 endpoint
        return JSONResponse(
            status_code=409,
            content={"detail": "mcp_server_not_local", "server_id": body.server_id},
        )

    conn = mcp_manager.get_connection(body.server_id)
    try:
        if body.op == "list":
            listed = await asyncio.wait_for(
                conn.session.list_tools(), timeout=settings.MCP_CALL_TIMEOUT
            )
            tools = [
                {
                    "name": item.name,
                    "description": item.description or "",
                    "inputSchema": (
                        getattr(item, "input_schema", None)
                        or getattr(item, "inputSchema", None)
                        or {"type": "object", "properties": {}}
                    ),
                }
                for item in listed.tools
            ]
            logger.info("mcp_forward_listed", server_id=body.server_id, count=len(tools),
                        request_id=body.request_id)
            return {"ok": True, "result": tools}

        if not body.tool:
            return JSONResponse(status_code=400, content={"detail": "tool is required"})
        result = await asyncio.wait_for(
            conn.session.call_tool(body.tool, arguments=body.arguments),
            timeout=settings.MCP_CALL_TIMEOUT,
        )
    except asyncio.TimeoutError as exc:
        logger.warning("mcp_forward_timeout", server_id=body.server_id, tool=body.tool,
                       request_id=body.request_id)
        return JSONResponse(status_code=504, content={"detail": f"tool call timeout: {exc}"})
    except Exception as exc:
        logger.warning("mcp_forward_failed", server_id=body.server_id, tool=body.tool,
                       error=str(exc), request_id=body.request_id)
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    logger.info(
        "mcp_forward_executed",
        server_id=body.server_id,
        tool=body.tool,
        user_id=body.user_id,
        hops=body.hops,
        request_id=body.request_id,
    )
    payload = result.model_dump() if hasattr(result, "model_dump") else result
    return {"ok": True, "result": payload}