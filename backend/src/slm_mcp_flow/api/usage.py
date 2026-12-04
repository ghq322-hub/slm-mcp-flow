# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from slm_mcp_flow.agent_runtime.billing import sum_cost
from slm_mcp_flow.agent_runtime.quota import get_quota
from slm_mcp_flow.db.models import UsageRecord
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.db.tenant import get_tenant_id

router = APIRouter(prefix="/usage")


@router.get("/quota")
async def quota(request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    return await get_quota(tenant, db)


@router.get("/records")
def list_records(request: Request, limit: int = 100, db: Session = Depends(get_db)):
    limit = min(max(limit, 1), 500)
    tenant = get_tenant_id(request)
    return (
        db.query(UsageRecord)
        .filter(UsageRecord.tenant_id == tenant)
        .order_by(UsageRecord.created_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/summary")
def summary(
    request: Request,
    group_by: str = Query("day", pattern="^(day|user|tool)$"),
    db: Session = Depends(get_db),
):
    tenant = get_tenant_id(request)
    rows = db.query(UsageRecord).filter(UsageRecord.tenant_id == tenant).all()

    total_prompt = sum(r.prompt_tokens or 0 for r in rows)
    total_completion = sum(r.completion_tokens or 0 for r in rows)
    total_tokens = sum(r.total_tokens or 0 for r in rows)
    total_cost = sum_cost([r.cost for r in rows])

    groups: dict[str, dict] = {}
    for r in rows:
        if group_by == "day":
            key = r.created_at.strftime("%Y-%m-%d") if r.created_at else "unknown"
        elif group_by == "user":
            key = r.user_id or "anonymous"
        else:
            key = r.tool_name or r.model or "llm"
        g = groups.setdefault(key, {"key": key, "total_tokens": 0, "cost": "0"})
        g["total_tokens"] += r.total_tokens or 0
        g["cost"] = sum_cost([g["cost"], r.cost])

    return {
        "total_records": len(rows),
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "total_cost": total_cost,
        "by_group": list(groups.values()),
    }
