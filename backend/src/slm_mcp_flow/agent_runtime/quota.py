# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""租户级配额与限流。

- 限流：基于 Redis ZSET 的 60s 滑动窗口统计请求数，超限 429。
- 每日配额：按自然日统计调用次数与 token 总量；调用次数超限在任务入口阻断，
  token 配额为记账口径（累加并在查询接口展示余量），不打断已生成的回答。
- 阈值优先级：租户在 `tenant_quotas` 表中的覆盖值 > settings 全局默认；覆盖字段为
  NULL 表示继承全局。-1 表示不限。
"""
import asyncio
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from slm_mcp_flow.config import settings
from slm_mcp_flow.db.models import TenantQuota
from slm_mcp_flow.db.redis import PREFIX_QUOTA, PREFIX_RATE, redis_client

_RATE_WINDOW_SECONDS = 60


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _calls_key(tenant: str) -> str:
    return f"{PREFIX_QUOTA}{tenant}:{_today()}:calls"


def _tokens_key(tenant: str) -> str:
    return f"{PREFIX_QUOTA}{tenant}:{_today()}:tokens"


def _rate_key(tenant: str) -> str:
    return f"{PREFIX_RATE}{tenant}"


def resolve_limits(db: Optional[Session], tenant: str) -> Dict[str, int]:
    """解析租户生效阈值：表内覆盖非空则用覆盖，否则回退 settings 全局默认。"""
    limits = {
        "daily_calls": settings.QUOTA_DAILY_CALLS,
        "daily_tokens": settings.QUOTA_DAILY_TOKENS,
        "rate_per_minute": settings.RATE_LIMIT_PER_MINUTE,
    }
    if db is None:
        return limits
    row = db.query(TenantQuota).filter(TenantQuota.tenant_id == tenant).first()
    if row is None:
        return limits
    if row.daily_calls is not None:
        limits["daily_calls"] = row.daily_calls
    if row.daily_tokens is not None:
        limits["daily_tokens"] = row.daily_tokens
    if row.rate_per_minute is not None:
        limits["rate_per_minute"] = row.rate_per_minute
    return limits


# 同步 SQLAlchemy 查询不能直接跑在事件循环里（会阻塞整个进程）；也不能借用
# anyio 的默认线程池——FastAPI 的同步依赖（get_db）会在整个请求生命周期占住那里的
# 令牌，高并发时本函数再申请令牌就会自锁。这里用独立线程池，与请求级线程池解耦。
_DB_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="quota-db")


async def _resolve_limits(db: Optional[Session], tenant: str) -> Dict[str, int]:
    if db is None:
        return resolve_limits(None, tenant)
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_DB_EXECUTOR, resolve_limits, db, tenant)


async def _incr(key: str, ttl: int) -> int:
    value = await redis_client.incr(key)
    if value == 1:
        await redis_client.expire(key, ttl)
    return value


async def _check_sliding_rate(tenant: str, limit: int) -> None:
    """60s 滑动窗口：清理窗口外成员、计入本次请求后计数，超限 429。"""
    if limit < 0:
        return
    key = _rate_key(tenant)
    now = time.time()
    cutoff = now - _RATE_WINDOW_SECONDS
    pipe = redis_client.pipeline()
    pipe.zremrangebyscore(key, 0, cutoff)
    pipe.zadd(key, {f"{now}:{secrets.token_hex(4)}": now})
    pipe.zcard(key)
    pipe.expire(key, _RATE_WINDOW_SECONDS + 5)
    _, _, count, _ = await pipe.execute()
    if count > limit:
        raise HTTPException(status_code=429, detail="rate limit exceeded, retry later")


async def check_and_consume(tenant: str, db: Optional[Session] = None) -> None:
    """入口校验：先限流，再扣每日调用配额。超限抛 429。"""
    # resolve_limits 走同步 SQLAlchemy Session，需移到线程池执行。
    limits = await _resolve_limits(db, tenant)
    await _check_sliding_rate(tenant, limits["rate_per_minute"])

    # 每日调用配额
    if limits["daily_calls"] >= 0:
        count = await _incr(_calls_key(tenant), 86400)
        if count > limits["daily_calls"]:
            raise HTTPException(status_code=429, detail="daily call quota exceeded")


async def add_tokens(tenant: str, tokens: int) -> None:
    """累加当日 token 用量（配额记账口径）。"""
    if tokens and tokens > 0:
        key = _tokens_key(tenant)
        value = await redis_client.incrby(key, tokens)
        if value == tokens:
            await redis_client.expire(key, 86400)


async def get_quota(tenant: str, db: Optional[Session] = None) -> Dict[str, object]:
    """返回当日配额用量与上限，供管理/报表接口查询。"""
    # 同上：同步 DB 查询不能在事件循环里直接跑。
    limits = await _resolve_limits(db, tenant)
    calls_raw = await redis_client.get(_calls_key(tenant))
    tokens_raw = await redis_client.get(_tokens_key(tenant))
    used_calls = int(calls_raw or 0)
    used_tokens = int(tokens_raw or 0)

    def _remaining(limit: int, used: int) -> int:
        return -1 if limit < 0 else max(0, limit - used)

    return {
        "tenant": tenant,
        "date": _today(),
        "limits": {
            "daily_calls": limits["daily_calls"],
            "daily_tokens": limits["daily_tokens"],
            "rate_per_minute": limits["rate_per_minute"],
        },
        "used": {"calls": used_calls, "tokens": used_tokens},
        "remaining": {
            "calls": _remaining(limits["daily_calls"], used_calls),
            "tokens": _remaining(limits["daily_tokens"], used_tokens),
        },
    }
