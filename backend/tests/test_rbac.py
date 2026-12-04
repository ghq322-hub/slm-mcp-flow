# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""RBAC 决策分支桩测试（内存 FakeSession，不连数据库）。

跨租户隔离的真实链路（A 租户不可读/调 B 租户数据）归集成测试覆盖；
这里用桩层锁定 RBAC 的放行/拒绝决策语义：未启用放行、admin 全权、
无角色拒绝、无匹配授权拒绝、全局授权与服务级授权匹配规则。
"""
import pytest

from slm_mcp_flow.db.models import RbacToolGrant, RbacUser, RbacUserRole
from slm_mcp_flow.rbac import ADMIN, assert_tool_permitted


class FakeQuery:
    def __init__(self, rows, match_rows=None):
        self._rows = rows
        self._match = rows if match_rows is None else match_rows

    def filter(self, *args):
        return self

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._match)


class FakeSession:
    def __init__(self, grants=(), match_grants=None, users=(), roles=()):
        self._grants = list(grants)
        self._match_grants = self._grants if match_grants is None else list(match_grants)
        self._data = {
            RbacUser: list(users),
            RbacUserRole: list(roles),
        }

    def query(self, model):
        if model is RbacToolGrant:
            return FakeQuery(self._grants, self._match_grants)
        return FakeQuery(self._data[model])


def _user(uid="u1"):
    return RbacUser(id=1, tenant_id="t1", username=uid)


def _role_link(code):
    return RbacUserRole(id=1, user_id=1, role_code=code)


def _grant(role, tool="calc", server_id=None):
    return RbacToolGrant(tenant_id="t1", role_code=role, tool_name=tool, server_id=server_id)


def test_rbac_disabled_when_no_grant_allows_any_user():
    db = FakeSession(grants=[], users=[_user()], roles=[])
    assert_tool_permitted(db, "t1", 1, "calc", "u1")  # 不抛异常即放行


def test_admin_role_is_allowed():
    db = FakeSession(
        grants=[_grant(ADMIN)],
        users=[_user()],
        roles=[_role_link(ADMIN)],
    )
    assert_tool_permitted(db, "t1", 1, "calc", "u1")


def test_user_with_no_role_is_rejected():
    db = FakeSession(grants=[_grant("editor")], users=[_user()], roles=[])
    with pytest.raises(PermissionError):
        assert_tool_permitted(db, "t1", 1, "calc", "u1")


def test_role_without_matching_grant_is_rejected():
    db = FakeSession(
        grants=[_grant("viewer")],
        match_grants=[],
        users=[_user()],
        roles=[_role_link("editor")],
    )
    with pytest.raises(PermissionError):
        assert_tool_permitted(db, "t1", 1, "calc", "u1")


def test_global_grant_is_allowed_across_servers():
    db = FakeSession(
        grants=[_grant("editor", server_id=None)],
        users=[_user()],
        roles=[_role_link("editor")],
    )
    assert_tool_permitted(db, "t1", 7, "calc", "u1")


def test_server_scoped_grant_match_is_allowed():
    db = FakeSession(
        grants=[_grant("editor", server_id=1)],
        users=[_user()],
        roles=[_role_link("editor")],
    )
    assert_tool_permitted(db, "t1", 1, "calc", "u1")


def test_server_scoped_grant_mismatch_is_rejected():
    db = FakeSession(
        grants=[_grant("editor", server_id=2)],
        users=[_user()],
        roles=[_role_link("editor")],
    )
    with pytest.raises(PermissionError):
        assert_tool_permitted(db, "t1", 1, "calc", "u1")
