# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the License for the specific language governing permissions and
# limitations under the License.
"""一次性兑换码接口测试：token 不再通过跳转 URL 传递。"""
import asyncio

import pytest
from fastapi import HTTPException

from slm_mcp_flow.api import auth
from slm_mcp_flow.db.redis import PREFIX_EXCHANGE


def test_exchange_consumes_code_and_returns_token(monkeypatch):
    seen = {}

    async def fake_getdel(key):
        seen["key"] = key
        return "session-jwt"

    monkeypatch.setattr(auth.redis_client, "getdel", fake_getdel)
    result = asyncio.run(auth.exchange_session_code(auth.ExchangeIn(code="abcdefgh1234")))

    assert result == {"access_token": "session-jwt", "token_type": "bearer"}
    assert seen["key"] == f"{PREFIX_EXCHANGE}abcdefgh1234"


def test_exchange_rejects_expired_or_replayed_code(monkeypatch):
    async def fake_getdel(_key):
        return None

    monkeypatch.setattr(auth.redis_client, "getdel", fake_getdel)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(auth.exchange_session_code(auth.ExchangeIn(code="abcdefgh1234")))
    assert exc.value.status_code == 400


def test_exchange_code_length_is_validated():
    with pytest.raises(Exception):
        auth.ExchangeIn(code="short")