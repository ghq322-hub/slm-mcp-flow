# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file for license information.

"""启动恢复回归：重启后必须按库里记录重建 MCP 连接。"""

from types import SimpleNamespace

import pytest

from slm_mcp_flow.api import mcp_servers as api_module


class _FakeQuery:
    def __init__(self, rows):
        self._rows = rows

    def order_by(self, *_args, **_kwargs):
        return self

    def all(self):
        return self._rows


class _FakeSession:
    def __init__(self, rows):
        self._rows = rows
        self.closed = False

    def query(self, *_args, **_kwargs):
        return _FakeQuery(self._rows)

    def close(self):
        self.closed = True


def _server(sid: int, transport: str = "stdio"):
    return SimpleNamespace(id=sid, transport_type=transport, config={"command": "python", "args": ["x.py"]})


@pytest.mark.asyncio
async def test_restore_registers_all_servers(monkeypatch):
    rows = [_server(1), _server(2)]
    session = _FakeSession(rows)
    monkeypatch.setattr("slm_mcp_flow.db.session.SessionLocal", lambda: session)

    registered = []

    async def fake_register(server_id, transport_type, config):
        registered.append((server_id, transport_type, config))
        return object()

    monkeypatch.setattr(api_module.mcp_manager, "register_server", fake_register)

    stats = await api_module.restore_servers_from_db()

    assert registered == [(1, "stdio", rows[0].config), (2, "stdio", rows[1].config)]
    assert stats == {"total": 2, "restored": 2, "failed": 0}
    assert session.closed is True


@pytest.mark.asyncio
async def test_restore_survives_single_failure(monkeypatch):
    rows = [_server(1), _server(2)]
    session = _FakeSession(rows)
    monkeypatch.setattr("slm_mcp_flow.db.session.SessionLocal", lambda: session)

    async def flaky_register(server_id, transport_type, config):
        if server_id == 1:
            raise RuntimeError("stdio process exited")
        return object()

    monkeypatch.setattr(api_module.mcp_manager, "register_server", flaky_register)

    stats = await api_module.restore_servers_from_db()

    # 一个失败不影响另一个恢复，也不抛异常打断启动
    assert stats == {"total": 2, "restored": 1, "failed": 1}