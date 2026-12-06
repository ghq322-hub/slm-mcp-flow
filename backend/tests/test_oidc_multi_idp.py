# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.
"""多 IdP 登录流程测试：真 HTTP + 真 RSA 验签，不 mock 我们的协议实现。

覆盖：登录跳转选对身份源、/config 不泄漏 secret、回调按 state 里的 idp 换 token、
issuer 不匹配的 id_token 被拒、discovery 端点补齐与缓存。
"""
import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from slm_mcp_flow.api import auth
from slm_mcp_flow.db.redis import PREFIX_OIDC_STATE
from slm_mcp_flow.security.oidc import (
    OidcProvider,
    clear_oidc_provider_resolver,
    fill_provider_endpoints,
    register_oidc_provider_resolver,
)

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CLIENT = "client-acme"


def _jwks():
    nums = KEY.public_key().public_numbers()
    import base64

    def b64(i: int) -> str:
        raw = i.to_bytes((i.bit_length() + 7) // 8, "big")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    return {"keys": [{"kty": "RSA", "kid": "k1", "use": "sig", "alg": "RS256",
                      "n": b64(nums.n), "e": b64(nums.e)}]}


def _token(issuer: str, sub: str = "user-1", aud: str = CLIENT, nonce: str = "") -> str:
    payload = {"iss": issuer, "aud": aud, "sub": sub, "email": f"{sub}@acme.test",
               "name": "Alice", "iat": int(time.time()), "exp": int(time.time()) + 300}
    if nonce:
        payload["nonce"] = nonce
    return pyjwt.encode(payload, KEY, algorithm="RS256", headers={"kid": "k1"})


class _Idp(BaseHTTPRequestHandler):
    issuer = ""
    hits = {"discovery": 0, "token": 0}
    last_form = {}

    def log_message(self, *a):
        pass

    def _json(self, payload, code=200):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/.well-known/openid-configuration"):
            _Idp.hits["discovery"] += 1
            return self._json({
                "issuer": _Idp.issuer,
                "authorization_endpoint": f"{_Idp.issuer}/authorize",
                "token_endpoint": f"{_Idp.issuer}/token",
                "jwks_uri": f"{_Idp.issuer}/jwks",
            })
        if self.path == "/jwks":
            return self._json(_jwks())
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path == "/token":
            _Idp.hits["token"] += 1
            length = int(self.headers.get("Content-Length") or 0)
            form = parse_qs(self.rfile.read(length).decode())
            _Idp.last_form = {k: v[0] for k, v in form.items()}
            return self._json({"id_token": _token(_Idp.issuer), "access_token": "at"})
        self.send_response(404)
        self.end_headers()


def start_idp():
    srv = HTTPServer(("127.0.0.1", 0), _Idp)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    issuer = f"http://127.0.0.1:{srv.server_port}"
    _Idp.issuer = issuer
    return srv, issuer


@pytest.fixture()
def idp():
    srv, issuer = start_idp()
    _Idp.hits = {"discovery": 0, "token": 0}
    auth._jwks_clients.clear()
    yield issuer
    srv.shutdown()
    clear_oidc_provider_resolver()


class _Resolver:
    def __init__(self, providers):
        self.providers = providers

    def list_providers(self):
        return list(self.providers)

    def resolve(self, *, idp_id=None, email=None):
        if idp_id:
            return next((p for p in self.providers if p.id == idp_id), None)
        return self.providers[0] if len(self.providers) == 1 else None


def _provider(idp_id: str, issuer: str) -> OidcProvider:
    return OidcProvider(id=idp_id, issuer=issuer, client_id=CLIENT, client_secret="s3cret",
                        name=idp_id.upper())


def test_config_lists_providers_without_secrets(idp):
    register_oidc_provider_resolver(_Resolver([_provider("acme", idp)]))
    cfg = asyncio.run(auth.auth_config())

    assert cfg["mode"] == "multi" and cfg["enabled"] is True
    assert cfg["providers"][0]["id"] == "acme"
    assert "s3cret" not in json.dumps(cfg)


def test_login_redirects_to_resolved_idp_and_records_idp_in_state(idp, monkeypatch):
    stored = {}

    async def fake_set(key, value, ex=None):
        stored[key] = value

    monkeypatch.setattr(auth.redis_client, "set", fake_set)
    register_oidc_provider_resolver(_Resolver([_provider("acme", idp)]))

    resp = asyncio.run(auth.oidc_login(request=None, idp="acme"))

    query = parse_qs(urlparse(resp.headers["location"]).query)
    assert resp.headers["location"].startswith(f"{idp}/authorize")
    assert query["client_id"] == [CLIENT]
    assert query["redirect_uri"] == [auth.settings.OIDC_REDIRECT_URI]
    state = query["state"][0]
    assert json.loads(stored[f"{PREFIX_OIDC_STATE}{state}"])["idp"] == "acme"


def test_login_rejects_unknown_idp(idp):
    register_oidc_provider_resolver(_Resolver([_provider("acme", idp)]))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(auth.oidc_login(request=None, idp="nope"))
    assert exc.value.status_code == 400


def test_callback_exchanges_with_the_idp_named_in_state(idp, monkeypatch):
    issued = {}

    async def fake_get(key):
        return json.dumps({"idp": "acme", "nonce": ""})

    async def fake_delete(key):
        return 1

    async def fake_set(key, value, ex=None):
        return True

    async def fake_issue_session(**kwargs):
        issued.update(kwargs)
        return "session-token"

    monkeypatch.setattr(auth.redis_client, "get", fake_get)
    monkeypatch.setattr(auth.redis_client, "delete", fake_delete)
    monkeypatch.setattr(auth.redis_client, "set", fake_set)
    monkeypatch.setattr(auth, "issue_session", fake_issue_session)
    monkeypatch.setattr(auth, "_write_audit", lambda *a, **kw: None)
    register_oidc_provider_resolver(_Resolver([_provider("acme", idp)]))

    resp = asyncio.run(auth.oidc_callback(code="authcode123456", state="st", db=object()))

    assert "code=" in resp.headers["location"]
    assert issued["sub"] == "user-1"
    assert _Idp.last_form["client_secret"] == "s3cret"
    assert _Idp.last_form["code"] == "authcode123456"


def test_callback_rejects_token_from_another_issuer(idp, monkeypatch):
    """state 说走 acme，但 token 是别的 issuer 签的 —— 必须拒绝。"""
    import slm_mcp_flow.api.auth as mod

    async def fake_get(key):
        return json.dumps({"idp": "acme", "nonce": ""})

    async def fake_delete(key):
        return 1

    monkeypatch.setattr(auth.redis_client, "get", fake_get)
    monkeypatch.setattr(auth.redis_client, "delete", fake_delete)
    monkeypatch.setattr(auth, "_write_audit", lambda *a, **kw: None)
    register_oidc_provider_resolver(_Resolver([_provider("acme", idp)]))

    original = mod._verify_provider_id_token

    async def wrong_issuer(provider, token, nonce=None):
        forged = _token("https://evil.example")
        return await original(provider, forged, nonce)

    monkeypatch.setattr(mod, "_verify_provider_id_token", wrong_issuer)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(auth.oidc_callback(code="authcode123456", state="st", db=object()))
    assert exc.value.status_code == 401


def test_provider_endpoints_filled_from_discovery_and_cached(idp):
    provider = OidcProvider(id="acme", issuer=idp, client_id=CLIENT)

    filled = asyncio.run(fill_provider_endpoints(provider))
    assert filled.token_endpoint == f"{idp}/token"
    assert filled.jwks_uri == f"{idp}/jwks"

    again = OidcProvider(id="acme", issuer=idp, client_id=CLIENT)
    asyncio.run(fill_provider_endpoints(again))
    assert _Idp.hits["discovery"] == 1, "discovery 应按 issuer 缓存，不应重复拉取"


def test_missing_client_secret_is_a_server_error(idp):
    provider = OidcProvider(id="acme", issuer=idp, client_id=CLIENT, token_endpoint=f"{idp}/token")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(auth._exchange_code_with_provider(provider, "code", None))
    assert exc.value.status_code == 500