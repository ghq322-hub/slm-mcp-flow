# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from slm_mcp_flow.db.models import AuditLog
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.db.tenant import get_tenant_id

router = APIRouter(prefix="/audit")


@router.get("/logs")
def get_logs(request: Request, limit: int = 50, db: Session = Depends(get_db)):
    limit = min(max(limit, 1), 200)
    tenant = get_tenant_id(request)
    return (
        db.query(AuditLog)
        .filter(AuditLog.tenant_id == tenant)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
