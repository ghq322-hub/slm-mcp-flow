# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from slm_mcp_flow.db.models import McpServer
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.db.tenant import get_tenant_id
from slm_mcp_flow.mcp_gateway.manager import mcp_manager
from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy
from slm_mcp_flow.utils.logger import logger

router = APIRouter(prefix="/mcp-servers")


class McpServerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    transport_type: str = Field(..., pattern="^(stdio|sse)$")
    config: dict
    allowed_tools: Optional[List[str]] = None


def _get_tenant_server(db: Session, tenant: str, server_id: int) -> McpServer:
    server = (
        db.query(McpServer)
        .filter(McpServer.id == server_id, McpServer.tenant_id == tenant)
        .first()
    )
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return server


@router.post("/")
async def create_server(body: McpServerCreate, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    srv = McpServer(
        tenant_id=tenant,
        name=body.name,
        transport_type=body.transport_type,
        config=body.config,
        allowed_tools=body.allowed_tools,
    )
    db.add(srv)
    db.commit()
    db.refresh(srv)
    try:
        await mcp_manager.register_server(srv.id, srv.transport_type, srv.config)
        srv.status = "running"
    except Exception as e:
        srv.status = "error"
        db.commit()
        raise HTTPException(status_code=400, detail=f"connect failed: {e}")
    db.commit()
    return srv


@router.get("/")
def list_servers(request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    return (
        db.query(McpServer)
        .filter(McpServer.tenant_id == tenant)
        .order_by(McpServer.id.desc())
        .all()
    )


@router.get("/{server_id}/tools")
async def get_tools(server_id: int, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    _get_tenant_server(db, tenant, server_id)
    proxy = ToolProxy(db, tenant_id=tenant)
    try:
        return await proxy.list_tools(server_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


async def restore_servers_from_db() -> Dict[str, int]:
    """进程启动时恢复库里已注册的 MCP Server 连接。

    连接只存在于进程内存里，重启（发版、Pod 重建）后若不恢复，所有已注册
    服务的工具都会一直报 "MCP server not connected"，只能重新注册才能恢复。
    这里做尽力而为的重建：单个失败不阻断启动，只把状态标记为 error。
    """
    from slm_mcp_flow.db.session import SessionLocal

    db = SessionLocal()
    try:
        servers = db.query(McpServer).order_by(McpServer.id.asc()).all()
        rows = [(s.id, s.transport_type, s.config) for s in servers]
    finally:
        db.close()

    stats = {"total": len(rows), "restored": 0, "failed": 0}
    for server_id, transport_type, config in rows:
        try:
            await mcp_manager.register_server(server_id, transport_type, config)
            stats["restored"] += 1
            logger.info("mcp_server_restored", server_id=server_id)
        except Exception as e:  # noqa: BLE001 - 单个服务失败不应阻断启动
            stats["failed"] += 1
            logger.warning("mcp_server_restore_failed", server_id=server_id, error=str(e))
    return stats
