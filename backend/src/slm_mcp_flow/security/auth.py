# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""会话鉴权：OIDC 登录后签发内部 HS256 JWT，会话状态落 Redis（可跨实例共享、可吊销）。

说明：
- 本模块负责内部会话 token 的签发/校验/登出与当前用户解析；外部 IdP 交换在 api/auth.py。
- JWT 携带 jti（会话 ID），用户 claims 存 Redis；校验时除解 JWT 外还需会话存在，登出即删 Redis 实现吊销。
- 未配置 OIDC_CLIENT_ID / OIDC_ENABLED=False 时，按 ANONYMOUS_ALLOWED 放行匿名调用，保持可独立演示。
"""
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from fastapi import HTTPException, Request

from slm_mcp_flow.config import settings
from slm_mcp_flow.db.redis import PREFIX_SESSION, redis_client

ANONYMOUS_USER = {"sub": "anonymous", "username": "anonymous", "name": "匿名用户", "roles": []}


def _session_key(jti: str) -> str:
    return f"{PREFIX_SESSION}{jti}"


def _expire_seconds() -> int:
    return settings.JWT_EXPIRE_MINUTES * 60


def create_session_token(
    sub: str,
    username: Optional[str] = None,
    name: Optional[str] = None,
    tenant: str = "default",
    roles: Optional[list[str]] = None,
    groups: Optional[list[str]] = None,
    jti: Optional[str] = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "username": username or sub,
        "name": name or username or sub,
        "tenant": tenant,
        "roles": roles or [],
        "groups": groups or [],
        "jti": jti or secrets.token_urlsafe(24),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


async def issue_session(
    sub: str,
    username: Optional[str] = None,
    name: Optional[str] = None,
    tenant: str = "default",
    roles: Optional[list[str]] = None,
    groups: Optional[list[str]] = None,
) -> str:
    """签发会话：生成 jti，JWT + Redis 会话记录一起落地。"""
    jti = secrets.token_urlsafe(24)
    token = create_session_token(
        sub=sub, username=username, name=name, tenant=tenant, roles=roles,
        groups=groups, jti=jti,
    )
    session = {
        "sub": sub,
        "username": username or sub,
        "name": name or username or sub,
        "tenant": tenant,
        "roles": roles or [],
        "groups": groups or [],
    }
    await redis_client.set(_session_key(jti), json.dumps(session, ensure_ascii=False), ex=_expire_seconds())
    return token


async def revoke_session(token: str) -> None:
    """登出：吊销 Redis 会话（JWT 在过期前即失效）。"""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.InvalidTokenError:
        return
    jti = payload.get("jti")
    if jti:
        await redis_client.delete(_session_key(jti))


def decode_session_token(token: str) -> Dict[str, Any]:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="invalid token")


def _extract_bearer(request: Request) -> Optional[str]:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


async def get_current_user(request: Request) -> Dict[str, Any]:
    """解析当前调用用户。

    优先级：内部 JWT(Authorization Bearer，校验 Redis 会话) -> X-User-Id 调试头 -> 匿名。
    OIDC 启用但未带有效 token 且不允许匿名时 401。
    """
    token = _extract_bearer(request)
    if token:
        payload = decode_session_token(token)
        jti = payload.get("jti")
        if jti:
            raw = await redis_client.get(_session_key(jti))
            if not raw:
                raise HTTPException(status_code=401, detail="session revoked or expired")
            session = json.loads(raw)
            return {
                "sub": session.get("sub", payload.get("sub")),
                "username": session.get("username", payload.get("username")),
                "name": session.get("name", payload.get("name")),
                "tenant": session.get("tenant", payload.get("tenant", "default")),
                "roles": session.get("roles") or payload.get("roles") or [],
                "groups": session.get("groups") or payload.get("groups") or [],
            }
        # 兼容无 jti 的旧 token（直解 claims）
        return {
            "sub": payload.get("sub"),
            "username": payload.get("username"),
            "name": payload.get("name"),
            "tenant": payload.get("tenant", "default"),
            "roles": payload.get("roles") or [],
            "groups": payload.get("groups") or [],
        }

    header_user = request.headers.get("X-User-Id")
    if header_user:
        return {"sub": header_user, "username": header_user, "name": header_user, "roles": []}

    if settings.OIDC_ENABLED and not settings.ANONYMOUS_ALLOWED:
        raise HTTPException(status_code=401, detail="authentication required")

    return dict(ANONYMOUS_USER)
