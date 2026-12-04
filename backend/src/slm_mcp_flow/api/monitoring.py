# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from slm_mcp_flow.agent_runtime.metrics import ack_alert, list_alerts, list_metrics
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.db.tenant import get_tenant_id

router = APIRouter(prefix="/monitoring")


@router.get("/metrics")
def metrics(request: Request, limit: int = 100, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    return list_metrics(db, tenant, limit)


@router.get("/alerts")
def alerts(
    request: Request,
    limit: int = 100,
    only_unacked: bool = False,
    db: Session = Depends(get_db),
):
    tenant = get_tenant_id(request)
    return list_alerts(db, tenant, limit, only_unacked)


@router.post("/alerts/{alert_id}/ack")
def acknowledge_alert(alert_id: int, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    if not ack_alert(db, tenant, alert_id):
        raise HTTPException(status_code=404, detail="alert not found")
    return {"ok": True}
