# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""SSO / OIDC 接入：发现配置 -> 授权跳转 -> code 换 token -> 签发内部会话 JWT。

说明：
- 未配置 OIDC_CLIENT_ID 或 OIDC_ENABLED=False 时，/auth/config 返回 enabled=false，前端走匿名。
- OIDC state 与登录会话均存 Redis，可跨多实例共享；state TTL 300s。
- 外部 id_token 默认经 JWKS 校验签名，并核对 issuer/audience/exp/nonce；
  OIDC_VERIFY_SIGNATURE=False 仅用于本地联调。
- 外部 claims 到内部身份的归一化走公开映射点 ``slm_mcp_flow.security.sso.resolve_identity``；
  多 IdP / SCIM / 群组->角色等增强实现属企业闭源包，社区版仅提供默认映射。
"""
import json
import secrets
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import httpx
import jwt as pyjwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from slm_mcp_flow.config import settings
from slm_mcp_flow.db.models import AuditLog, RbacUser, RbacUserRole
from slm_mcp_flow.db.redis import PREFIX_EXCHANGE, PREFIX_OIDC_STATE, redis_client
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.security.auth import get_current_user, issue_session, revoke_session
from slm_mcp_flow.security.password import verify_password
from slm_mcp_flow.security.oidc import (
    OidcProvider,
    OidcProviderError,
    fill_provider_endpoints,
    get_oidc_provider_resolver,
)
from slm_mcp_flow.security.sso import SSOIdentity, resolve_identity
from slm_mcp_flow.utils.security import mask_value, sanitize

router = APIRouter(prefix="/auth")


class ExchangeIn(BaseModel):
    """回调页提交的一次性兑换码。"""

    code: str = Field(..., min_length=8, max_length=128)


class LocalLoginIn(BaseModel):
    """本地账号密码登录。"""

    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)
    tenant: str = Field(default="default", max_length=64)

_STATE_TTL = 300
# 一次性兑换码有效期：只够前端回调页立即兑换，越短越安全
_EXCHANGE_TTL = 60
# 外部 IdP 常见非对称签名算法（HS 对称签名由 IdP 用 client_secret 时另作处理）
_VERIFY_ALGS = ["RS256", "RS384", "ES256", "ES384"]

# 发现文档缓存（只读配置，进程内缓存即可）
_discovery_cache: Optional[Dict[str, Any]] = None
# JWKS 客户端缓存（内含密钥集缓存）
_jwks_client: Optional[pyjwt.PyJWKClient] = None
# 多 IdP 模式：按 jwks_uri 缓存客户端（每个身份源一把）
_jwks_clients: Dict[str, pyjwt.PyJWKClient] = {}


async def _verify_id_token(
    id_token: str,
    discovery: Dict[str, Any],
    expected_nonce: Optional[str] = None,
) -> Dict[str, Any]:
    """校验并解析外部 id_token。

    开启 OIDC_VERIFY_SIGNATURE 时：校验签名、aud（=client_id）、iss、exp、nonce；
    关闭时仅解 claims（仅限本地联调，不可用于生产）。
    """
    if not settings.OIDC_VERIFY_SIGNATURE:
        claims = pyjwt.decode(id_token, options={"verify_signature": False})
    else:
        global _jwks_client
        jwks_url = settings.OIDC_JWKS_URL or discovery.get("jwks_uri")
        if not jwks_url:
            raise HTTPException(status_code=500, detail="OIDC jwks_uri not configured")

        if _jwks_client is None:
            _jwks_client = pyjwt.PyJWKClient(jwks_url)

        signing_key = _jwks_client.get_signing_key_from_jwt(id_token)
        issuer = settings.OIDC_ISSUER or discovery.get("issuer")
        decode_kwargs: Dict[str, Any] = {
            "key": signing_key.key,
            "algorithms": _VERIFY_ALGS,
            "audience": settings.OIDC_CLIENT_ID,
            "options": {"verify_exp": True},
            "leeway": settings.OIDC_LEEWAY_SECONDS,
        }
        if issuer:
            decode_kwargs["issuer"] = issuer
        try:
            claims = pyjwt.decode(id_token, **decode_kwargs)
        except pyjwt.PyJWTError as exc:
            raise HTTPException(status_code=401, detail=f"invalid id_token: {exc}")

    if settings.OIDC_NONCE_ENABLED and expected_nonce is not None:
        if claims.get("nonce") != expected_nonce:
            raise HTTPException(status_code=401, detail="id_token nonce mismatch")
    return claims


async def _fetch_discovery() -> Dict[str, Any]:
    global _discovery_cache
    if _discovery_cache is not None:
        return _discovery_cache
    if not settings.OIDC_DISCOVERY_URL:
        raise HTTPException(status_code=500, detail="OIDC discovery URL not configured")
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(settings.OIDC_DISCOVERY_URL)
        resp.raise_for_status()
        _discovery_cache = resp.json()
    return _discovery_cache


async def _provider(provider_id: str) -> OidcProvider:
    """多 IdP 模式：按 id 取身份源并补齐端点；解析不出转 400。"""
    resolver = get_oidc_provider_resolver()
    if resolver is None:
        raise HTTPException(status_code=500, detail="no oidc provider resolver registered")
    found = resolver.resolve(idp_id=provider_id)
    if not found:
        raise HTTPException(status_code=400, detail=f"unknown identity provider: {provider_id}")
    try:
        return await fill_provider_endpoints(found)
    except OidcProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


async def _verify_provider_id_token(
    provider: OidcProvider,
    id_token: str,
    expected_nonce: Optional[str] = None,
) -> Dict[str, Any]:
    """按单个身份源的 issuer/audience/jwks 校验 id_token。

    与单 issuer 版本的区别：issuer 与 audience 来自 provider 而非全局 settings，
    因此一个进程里可以并存任意多个 IdP，互不串味。
    """
    if not provider.verify_signature:
        claims = pyjwt.decode(id_token, options={"verify_signature": False})
    else:
        if not provider.jwks_uri:
            raise HTTPException(status_code=500, detail="idp jwks_uri not configured")
        client = _jwks_clients.get(provider.jwks_uri)
        if client is None:
            client = pyjwt.PyJWKClient(provider.jwks_uri)
            _jwks_clients[provider.jwks_uri] = client
        signing_key = client.get_signing_key_from_jwt(id_token)
        decode_kwargs: Dict[str, Any] = {
            "key": signing_key.key,
            "algorithms": _VERIFY_ALGS,
            "audience": provider.client_id,
            "options": {"verify_exp": True},
            "leeway": settings.OIDC_LEEWAY_SECONDS,
        }
        if provider.issuer:
            decode_kwargs["issuer"] = provider.issuer
        try:
            claims = pyjwt.decode(id_token, **decode_kwargs)
        except pyjwt.PyJWTError as exc:
            raise HTTPException(status_code=401, detail=f"invalid id_token: {exc}")

    if settings.OIDC_NONCE_ENABLED and expected_nonce is not None:
        if claims.get("nonce") != expected_nonce:
            raise HTTPException(status_code=401, detail="id_token nonce mismatch")
    return claims


async def _exchange_code_with_provider(
    provider: OidcProvider, code: str, expected_nonce: Optional[str]
) -> Dict[str, Any]:
    """用授权码向**该身份源**换 token，并返回已校验的 claims。"""
    if not provider.client_secret and provider.token_auth_method != "none":
        raise HTTPException(status_code=500, detail=f"idp '{provider.id}' client_secret not configured")

    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.OIDC_REDIRECT_URI,
        "client_id": provider.client_id,
    }
    auth = None
    if provider.token_auth_method == "client_secret_basic":
        auth = (provider.client_id, provider.client_secret or "")
    elif provider.token_auth_method != "none":
        form["client_secret"] = provider.client_secret or ""

    async with httpx.AsyncClient(timeout=10) as client:
        token_resp = await client.post(
            provider.token_endpoint, data=form, auth=auth, headers={"Accept": "application/json"}
        )
        if token_resp.status_code >= 400:
            # 不要把 IdP 的原始错误体回给前端（可能含 client_id/redirect 细节）
            raise HTTPException(
                status_code=401,
                detail=f"token exchange failed for idp '{provider.id}': {token_resp.status_code}",
            )
        tokens = token_resp.json()

        id_token = tokens.get("id_token")
        if id_token:
            return await _verify_provider_id_token(provider, id_token, expected_nonce)
        if provider.userinfo_endpoint:
            userinfo_resp = await client.get(
                provider.userinfo_endpoint,
                headers={"Authorization": f"Bearer {tokens.get('access_token')}"},
            )
            userinfo_resp.raise_for_status()
            return userinfo_resp.json()
    raise HTTPException(status_code=401, detail=f"idp '{provider.id}' returned no id_token or userinfo")


def _write_audit(
    db: Session,
    status: str,
    identity: Optional[SSOIdentity],
    error: Optional[str] = None,
) -> None:
    payload: Dict[str, Any] = {}
    if identity is not None:
        payload = {
            "sub": identity.sub,
            "username": identity.username,
            "tenant": identity.tenant,
            "roles": identity.roles,
            "groups": identity.groups,
            "idp": identity.idp,
        }
    entry = AuditLog(
        tenant_id=identity.tenant if identity else "default",
        kind="oidc_login",
        user_id=identity.username if identity else None,
        status=status,
        payload=sanitize(payload),
        error=mask_value(error) if error else None,
    )
    db.add(entry)
    db.commit()


@router.get("/config")
async def auth_config() -> Dict[str, Any]:
    resolver = get_oidc_provider_resolver()
    if resolver is not None:
        # 多 IdP 模式：前端列身份源让用户选（或按邮箱域名自动选）
        providers = [p.to_public() for p in resolver.list_providers()]
        return {
            "enabled": bool(providers),
            "mode": "multi",
            "providers": providers,
            "redirect_uri": settings.OIDC_REDIRECT_URI,
            "verify_signature": settings.OIDC_VERIFY_SIGNATURE,
            "nonce_enabled": settings.OIDC_NONCE_ENABLED,
            "local_enabled": settings.LOCAL_AUTH_ENABLED,
        }
    enabled = settings.OIDC_ENABLED and bool(settings.OIDC_CLIENT_ID)
    return {
        "enabled": enabled,
        "mode": "single",
        "client_id": settings.OIDC_CLIENT_ID if enabled else None,
        "redirect_uri": settings.OIDC_REDIRECT_URI if enabled else None,
        "verify_signature": settings.OIDC_VERIFY_SIGNATURE,
        "nonce_enabled": settings.OIDC_NONCE_ENABLED,
        # 本地账号密码登录是否可用；前端据此决定"直接进后台"还是"先登录"
        "local_enabled": settings.LOCAL_AUTH_ENABLED,
    }


@router.get("/login")
async def oidc_login(request: Request, idp: Optional[str] = None, email: Optional[str] = None):
    resolver = get_oidc_provider_resolver()
    if resolver is not None:
        # 多 IdP：显式 idp 优先，其次按邮箱域名；都没有且只配了一个就选它
        provider = resolver.resolve(idp_id=idp, email=email)
        if provider is None:
            raise HTTPException(
                status_code=400,
                detail="no identity provider matched; pass idp=<id> or email=<user@domain>",
            )
        provider = await _provider(provider.id)
        state = secrets.token_urlsafe(24)
        nonce = secrets.token_urlsafe(24) if settings.OIDC_NONCE_ENABLED else ""
        await redis_client.set(
            f"{PREFIX_OIDC_STATE}{state}",
            json.dumps({"nonce": nonce, "idp": provider.id}),
            ex=_STATE_TTL,
        )
        params = {
            "response_type": "code",
            "client_id": provider.client_id,
            "redirect_uri": settings.OIDC_REDIRECT_URI,
            "scope": provider.scopes,
            "state": state,
        }
        params.update(provider.extra_auth_params)
        if nonce:
            params["nonce"] = nonce
        return RedirectResponse(f"{provider.authorization_endpoint}?{urlencode(params)}")

    if not (settings.OIDC_ENABLED and settings.OIDC_CLIENT_ID):
        raise HTTPException(status_code=400, detail="OIDC not enabled")
    discovery = await _fetch_discovery()
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24) if settings.OIDC_NONCE_ENABLED else ""
    await redis_client.set(
        f"{PREFIX_OIDC_STATE}{state}",
        json.dumps({"nonce": nonce}),
        ex=_STATE_TTL,
    )

    params = {
        "response_type": "code",
        "client_id": settings.OIDC_CLIENT_ID,
        "redirect_uri": settings.OIDC_REDIRECT_URI,
        "scope": "openid email profile",
        "state": state,
    }
    if nonce:
        params["nonce"] = nonce
    authorize_url = f"{discovery['authorization_endpoint']}?{urlencode(params)}"
    return RedirectResponse(authorize_url)


@router.post("/login")
async def local_login(body: LocalLoginIn, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """本地账号密码登录（社区版开箱可用），签发与 OIDC 同一套内部会话 JWT。

    安全约定：
    - 未开启 LOCAL_AUTH_ENABLED 直接拒绝，避免无意暴露口令入口；
    - 账号不存在与口令错误返回同一文案，避免枚举用户；
    - 密码哈希用 PBKDF2-SHA256，存储串自带迭代数，便于后续升级；
    - 成功/失败都写审计（kind=local_login），失败原因只记"凭据无效"。
    """
    if not settings.LOCAL_AUTH_ENABLED:
        raise HTTPException(status_code=400, detail="local password login disabled")

    user = (
        db.query(RbacUser)
        .filter(RbacUser.tenant_id == body.tenant, RbacUser.username == body.username)
        .first()
    )
    ok = user is not None and verify_password(body.password, user.password_hash)

    db.add(
        AuditLog(
            tenant_id=body.tenant,
            kind="local_login",
            user_id=body.username,
            status="success" if ok else "error",
            payload=sanitize({"username": body.username, "tenant": body.tenant}),
            error=None if ok else "invalid credentials",
        )
    )
    db.commit()
    if not ok or user is None:
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    roles = [
        r.role_code
        for r in db.query(RbacUserRole).filter(RbacUserRole.user_id == user.id).all()
    ]
    token = await issue_session(
        sub=user.username,
        username=user.username,
        name=user.display_name or user.username,
        tenant=body.tenant,
        roles=roles,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "username": user.username,
            "name": user.display_name or user.username,
            "tenant": body.tenant,
            "roles": roles,
        },
    }


@router.get("/callback")
async def oidc_callback(
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(get_db),
):
    identity: Optional[SSOIdentity] = None
    try:
        if error:
            raise HTTPException(status_code=400, detail=f"authorization error: {error}")
        if not code or not state:
            raise HTTPException(status_code=400, detail="missing code or state")

        state_key = f"{PREFIX_OIDC_STATE}{state}"
        raw_state = await redis_client.get(state_key)
        if not raw_state:
            raise HTTPException(status_code=400, detail="invalid or expired state")
        await redis_client.delete(state_key)

        try:
            state_record = json.loads(raw_state) if raw_state != "1" else {}
        except json.JSONDecodeError:
            state_record = {}
        expected_nonce = state_record.get("nonce") or None
        state_idp = state_record.get("idp")

        provider: Optional[OidcProvider] = None
        discovery: Optional[Dict[str, Any]] = None
        if state_idp:
            provider = await _provider(state_idp)

        if provider is not None:
            claims = await _exchange_code_with_provider(provider, code, expected_nonce)
        else:
            discovery = await _fetch_discovery()
            async with httpx.AsyncClient(timeout=10) as client:
                token_resp = await client.post(
                    discovery["token_endpoint"],
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": settings.OIDC_REDIRECT_URI,
                        "client_id": settings.OIDC_CLIENT_ID,
                        "client_secret": settings.OIDC_CLIENT_SECRET,
                    },
                    headers={"Accept": "application/json"},
                )
                token_resp.raise_for_status()
                tokens = token_resp.json()

                claims: Dict[str, Any] = {}
                id_token = tokens.get("id_token")
                if id_token:
                    claims = await _verify_id_token(id_token, discovery, expected_nonce)
                elif "userinfo_endpoint" in discovery:
                    userinfo_resp = await client.get(
                        discovery["userinfo_endpoint"],
                        headers={"Authorization": f"Bearer {tokens.get('access_token')}"},
                    )
                    userinfo_resp.raise_for_status()
                    claims = userinfo_resp.json()

        identity = resolve_identity(claims)
        if provider is not None:
            identity.idp = provider.id
        else:
            identity.idp = settings.OIDC_ISSUER or (discovery or {}).get("issuer") or ""

        session_token = await issue_session(
            sub=identity.sub,
            username=identity.username,
            name=identity.name,
            tenant=identity.tenant,
            roles=identity.roles,
            groups=identity.groups,
        )
        _write_audit(db, "success", identity)

        sep = "&" if "?" in settings.OIDC_REDIRECT_URI else "?"
        # 安全：跳转 URL 里只放一次性兑换码（60s、单次、用后即删），不再放会话 token。
        exchange_code = secrets.token_urlsafe(32)
        await redis_client.set(
            f"{PREFIX_EXCHANGE}{exchange_code}", session_token, ex=_EXCHANGE_TTL
        )
        redirect = f"{settings.OIDC_REDIRECT_URI}{sep}{urlencode({'code': exchange_code})}"
        return RedirectResponse(redirect)
    except HTTPException as exc:
        _write_audit(db, "error", identity, str(exc.detail))
        raise
    except Exception as exc:  # 兜底：记录审计后转 500，不泄漏内部栈细节
        _write_audit(db, "error", identity, str(exc))
        raise HTTPException(status_code=500, detail=f"oidc callback failed: {exc}")


@router.post("/exchange")
async def exchange_session_code(body: ExchangeIn) -> Dict[str, Any]:
    """用回调页拿到的一次性 code 换取会话 token。

    安全设计：
    - code 60s 过期、单次有效（GETDEL 原子消费），泄露窗口极小；
    - token 走响应体，不再经过浏览器地址栏，避免进入历史记录、Referer 与代理日志；
    - 兑换成功即删除 code，重放会返回 400。
    """
    code = (body.code or "").strip()
    if not code:
        raise HTTPException(status_code=400, detail="missing code")
    try:
        token = await redis_client.getdel(f"{PREFIX_EXCHANGE}{code}")
    except Exception:
        token = None
    if not token:
        raise HTTPException(status_code=400, detail="invalid or expired code")
    return {"access_token": token, "token_type": "bearer"}


@router.post("/logout")
async def logout(request: Request):
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        await revoke_session(auth[7:].strip())
    return {"ok": True}


@router.get("/me")
def me(user: Dict[str, Any] = Depends(get_current_user)):
    return user
