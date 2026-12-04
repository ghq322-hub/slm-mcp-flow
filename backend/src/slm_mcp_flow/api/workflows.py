# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import hashlib
import json
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from slm_mcp_flow.agent_runtime.dag_engine import DagError, run_definition
from slm_mcp_flow.agent_runtime.quota import check_and_consume
from slm_mcp_flow.db.models import WorkflowTemplate
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.db.tenant import get_tenant_id
from slm_mcp_flow.mcp_gateway.tool_proxy import ToolProxy
from slm_mcp_flow.security.auth import get_current_user

router = APIRouter(prefix="/workflows")


class WorkflowTemplateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None
    definition: dict = Field(default_factory=dict)


class PublishIn(BaseModel):
    gray_percent: Optional[int] = Field(None, ge=0, le=100)


class WorkflowRunIn(BaseModel):
    user_query: str = Field(..., min_length=1)
    template_id: Optional[int] = None
    # 按名称选择已发布版本（与 template_id 二选一；template_id 优先）
    name: Optional[str] = None
    # 灰度路由哈希键（如用户/会话 ID），缺省用租户
    gray_key: Optional[str] = None
    definition: Optional[Dict[str, Any]] = None


def _next_version(db: Session, tenant: str, name: str) -> int:
    max_v = (
        db.query(func.max(WorkflowTemplate.version))
        .filter(WorkflowTemplate.tenant_id == tenant, WorkflowTemplate.name == name)
        .scalar()
    )
    return (max_v or 0) + 1


def _select_published(
    db: Session, tenant: str, name: str, gray_key: Optional[str]
) -> Optional[WorkflowTemplate]:
    """在同名已发布版本间按灰度比例选择：哈希落桶命中灰度版本，否则回退主版本。"""
    published = (
        db.query(WorkflowTemplate)
        .filter(
            WorkflowTemplate.tenant_id == tenant,
            WorkflowTemplate.name == name,
            WorkflowTemplate.status == "published",
        )
        .all()
    )
    if not published:
        return None
    bucket = int(
        hashlib.md5(f"{tenant}:{name}:{gray_key or tenant}".encode()).hexdigest(), 16
    ) % 100
    for wf in published:
        if wf.gray_percent > 0 and bucket < wf.gray_percent:
            return wf
    return next((w for w in published if w.gray_percent == 0), published[0])


@router.post("/run")
async def run_workflow(
    body: WorkflowRunIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    tenant = get_tenant_id(request)
    await check_and_consume(tenant, db)

    definition = body.definition
    wf: Optional[WorkflowTemplate] = None
    if body.template_id:
        wf = _get_or_404(db, tenant, body.template_id)
        definition = wf.definition
    elif body.name:
        wf = _select_published(db, tenant, body.name, body.gray_key)
        if wf is None:
            raise HTTPException(status_code=404, detail="no published workflow for this name")
        definition = wf.definition
    if not definition:
        raise HTTPException(status_code=400, detail="workflow definition is empty")

    proxy = ToolProxy(db, tenant_id=tenant)

    async def stream():
        try:
            async for event in run_definition(definition, body.user_query, proxy):
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
        except DagError as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


def _get_or_404(db: Session, tenant: str, wf_id: int) -> WorkflowTemplate:
    wf = (
        db.query(WorkflowTemplate)
        .filter(WorkflowTemplate.id == wf_id, WorkflowTemplate.tenant_id == tenant)
        .first()
    )
    if not wf:
        raise HTTPException(status_code=404, detail="workflow not found")
    return wf


@router.get("/")
def list_workflows(request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    return (
        db.query(WorkflowTemplate)
        .filter(WorkflowTemplate.tenant_id == tenant)
        .order_by(WorkflowTemplate.name.asc(), WorkflowTemplate.version.desc())
        .all()
    )


@router.post("/")
def create_workflow(body: WorkflowTemplateIn, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    wf = WorkflowTemplate(
        tenant_id=tenant,
        name=body.name,
        description=body.description,
        definition=body.definition,
        version=_next_version(db, tenant, body.name),
        status="draft",
        gray_percent=0,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return wf


@router.get("/{wf_id}")
def get_workflow(wf_id: int, request: Request, db: Session = Depends(get_db)):
    return _get_or_404(db, get_tenant_id(request), wf_id)


@router.put("/{wf_id}")
def update_workflow(wf_id: int, body: WorkflowTemplateIn, request: Request, db: Session = Depends(get_db)):
    wf = _get_or_404(db, get_tenant_id(request), wf_id)
    wf.name = body.name
    wf.description = body.description
    wf.definition = body.definition
    db.commit()
    db.refresh(wf)
    return wf


@router.delete("/{wf_id}")
def delete_workflow(wf_id: int, request: Request, db: Session = Depends(get_db)):
    wf = _get_or_404(db, get_tenant_id(request), wf_id)
    db.delete(wf)
    db.commit()
    return {"ok": True}


@router.post("/{wf_id}/publish")
def publish_workflow(
    wf_id: int, body: PublishIn, request: Request, db: Session = Depends(get_db)
):
    wf = _get_or_404(db, get_tenant_id(request), wf_id)
    wf.status = "published"
    wf.published_at = datetime.now()
    if body.gray_percent is not None:
        wf.gray_percent = body.gray_percent
    db.commit()
    db.refresh(wf)
    return wf


@router.post("/{wf_id}/archive")
def archive_workflow(wf_id: int, request: Request, db: Session = Depends(get_db)):
    wf = _get_or_404(db, get_tenant_id(request), wf_id)
    wf.status = "archived"
    wf.gray_percent = 0
    db.commit()
    db.refresh(wf)
    return wf


@router.post("/{wf_id}/clone-version")
def clone_version(wf_id: int, request: Request, db: Session = Depends(get_db)):
    src = _get_or_404(db, get_tenant_id(request), wf_id)
    clone = WorkflowTemplate(
        tenant_id=src.tenant_id,
        name=src.name,
        description=src.description,
        definition=src.definition,
        version=_next_version(db, src.tenant_id, src.name),
        status="draft",
        gray_percent=0,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    return clone
