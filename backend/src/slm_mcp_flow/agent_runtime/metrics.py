# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""工具级 SLA 指标与告警：记录耗时/状态，按阈值聚合生成告警并支持查询、确认。

失败聚合：按 (租户, 服务, 工具) 统计连续失败次数，达到阈值后合并为一条聚合告警；
未恢复前同键只更新该告警的连续次数，不逐条刷屏。成功调用后清零连续失败计数。

跨副本共享：连续失败计数与活跃聚合告警 id 存 Redis（多副本共享同一份状态）；
Redis 不可用时回退到进程内字典兜底，保证主流程不被告警状态存储阻断。
"""
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from slm_mcp_flow.config import settings
from slm_mcp_flow.db.models import AlertRecord, ToolMetric
from slm_mcp_flow.db.redis import (
    PREFIX_ALERT_ACTIVE,
    PREFIX_ALERT_FAIL,
    redis_client,
)

# 触发告警的状态 -> 级别
_ALERT_STATUS = {"timeout": "critical", "error": "warn"}
_FAILURE_STATUS = {"error", "timeout"}

_FAIL_TTL_SECONDS = 86400  # 连续失败计数 24h 未恢复则过期清理

# 进程内兜底状态（仅在 Redis 不可达时使用）
_local_consecutive: Dict[str, int] = {}
_local_active: Dict[str, int] = {}


def _bucket(tenant: str, server_id: Optional[int], tool_name: Optional[str]) -> str:
    return f"{tenant}:{server_id if server_id is not None else '-'}:{tool_name or '-'}"


async def _incr_fail(bucket: str) -> int:
    key = PREFIX_ALERT_FAIL + bucket
    try:
        count = await redis_client.incr(key)
        if count == 1:
            await redis_client.expire(key, _FAIL_TTL_SECONDS)
        return count
    except Exception:
        _local_consecutive[bucket] = _local_consecutive.get(bucket, 0) + 1
        return _local_consecutive[bucket]


async def _get_active(bucket: str) -> Optional[int]:
    key = PREFIX_ALERT_ACTIVE + bucket
    try:
        raw = await redis_client.get(key)
        return int(raw) if raw else None
    except Exception:
        return _local_active.get(bucket)


async def _set_active(bucket: str, alert_id: int) -> None:
    key = PREFIX_ALERT_ACTIVE + bucket
    try:
        await redis_client.set(key, alert_id)
    except Exception:
        _local_active[bucket] = alert_id


async def _reset(bucket: str) -> None:
    """成功调用：清零连续失败计数并解除活跃聚合告警关联。"""
    try:
        await redis_client.delete(PREFIX_ALERT_FAIL + bucket, PREFIX_ALERT_ACTIVE + bucket)
    except Exception:
        pass
    _local_consecutive.pop(bucket, None)
    _local_active.pop(bucket, None)


async def record_metric(
    db: Session,
    tenant: str,
    server_id: Optional[int],
    tool_name: Optional[str],
    latency_ms: int,
    status: str,
    error: Optional[str] = None,
) -> None:
    metric = ToolMetric(
        tenant_id=tenant,
        server_id=server_id,
        tool_name=tool_name,
        latency_ms=latency_ms,
        status=status,
        error=error,
    )
    db.add(metric)

    bucket = _bucket(tenant, server_id, tool_name)

    if status in _FAILURE_STATUS:
        await _record_failure(db, bucket, tenant, server_id, tool_name, status, error)
    else:
        await _reset(bucket)
        if status == "success" and latency_ms > settings.SLA_SLOW_MS:
            db.add(
                AlertRecord(
                    tenant_id=tenant,
                    level="warn",
                    source="tool",
                    server_id=server_id,
                    tool_name=tool_name,
                    message=f"tool '{tool_name}' slow call: {latency_ms}ms",
                )
            )

    db.commit()


async def _record_failure(
    db: Session,
    bucket: str,
    tenant: str,
    server_id: Optional[int],
    tool_name: Optional[str],
    status: str,
    error: Optional[str],
) -> None:
    count = await _incr_fail(bucket)

    threshold = settings.FAILURE_ALERT_THRESHOLD
    if count < threshold:
        return

    level = _ALERT_STATUS.get(status, "warn")
    message = f"tool '{tool_name}' 连续失败 {count} 次（{status}）: {error or 'unknown error'}"

    active_id = await _get_active(bucket)
    if active_id is not None:
        alert = db.query(AlertRecord).filter(AlertRecord.id == active_id).first()
        if alert is not None:
            alert.message = message
            return

    alert = AlertRecord(
        tenant_id=tenant,
        level=level,
        source="tool",
        server_id=server_id,
        tool_name=tool_name,
        message=message,
    )
    db.add(alert)
    db.flush()
    await _set_active(bucket, alert.id)


def list_metrics(db: Session, tenant: str, limit: int = 100) -> List[ToolMetric]:
    limit = min(max(limit, 1), 500)
    return (
        db.query(ToolMetric)
        .filter(ToolMetric.tenant_id == tenant)
        .order_by(ToolMetric.created_at.desc())
        .limit(limit)
        .all()
    )


def list_alerts(db: Session, tenant: str, limit: int = 100, only_unacked: bool = False) -> List[AlertRecord]:
    limit = min(max(limit, 1), 500)
    query = db.query(AlertRecord).filter(AlertRecord.tenant_id == tenant)
    if only_unacked:
        query = query.filter(AlertRecord.acknowledged == 0)
    return query.order_by(AlertRecord.created_at.desc()).limit(limit).all()


def ack_alert(db: Session, tenant: str, alert_id: int) -> bool:
    alert = (
        db.query(AlertRecord)
        .filter(AlertRecord.id == alert_id, AlertRecord.tenant_id == tenant)
        .first()
    )
    if not alert:
        return False
    alert.acknowledged = 1
    db.commit()
    return True
