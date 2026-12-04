# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""租户配额覆盖管理接口。

覆盖字段为 NULL 表示继承全局默认（settings）；-1 表示不限。
MVP 鉴权与既有 RBAC/管理路由保持一致，按 X-Tenant-Id 隔离。
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from slm_mcp_flow.db.models import TenantQuota
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.db.tenant import get_tenant_id

router = APIRouter(prefix="/quota")


class OverrideIn(BaseModel):
    daily_calls: Optional[int] = None
    daily_tokens: Optional[int] = None
    rate_per_minute: Optional[int] = None


def _serialize(row: TenantQuota) -> dict:
    return {
        "tenant_id": row.tenant_id,
        "daily_calls": row.daily_calls,
        "daily_tokens": row.daily_tokens,
        "rate_per_minute": row.rate_per_minute,
        "updated_at": row.updated_at,
    }


@router.get("/overrides")
def list_overrides(request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    rows = (
        db.query(TenantQuota)
        .filter(TenantQuota.tenant_id == tenant)
        .order_by(TenantQuota.id.asc())
        .all()
    )
    return [_serialize(r) for r in rows]


@router.put("/overrides")
def upsert_override(body: OverrideIn, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    row = db.query(TenantQuota).filter(TenantQuota.tenant_id == tenant).first()
    if row is None:
        row = TenantQuota(tenant_id=tenant)
        db.add(row)
    row.daily_calls = body.daily_calls
    row.daily_tokens = body.daily_tokens
    row.rate_per_minute = body.rate_per_minute
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.delete("/overrides/{tenant_id}")
def delete_override(tenant_id: str, db: Session = Depends(get_db)):
    row = db.query(TenantQuota).filter(TenantQuota.tenant_id == tenant_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="quota override not found")
    db.delete(row)
    db.commit()
    return {"tenant_id": tenant_id, "deleted": True}
