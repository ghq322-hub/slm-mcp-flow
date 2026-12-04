# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""轻量 RBAC：租户 -> 用户 -> 角色 -> 工具授权。

说明：
- 当当前租户不存在任何工具授权记录时，视为 RBAC 未启用，向后兼容放行（仍受服务级白名单约束）。
- admin 角色拥有全部工具权限。
- 授权可按 server_id 限定，server_id 为 null 表示该租户内全局授权。
"""
from typing import Optional, Set

from sqlalchemy.orm import Session

from slm_mcp_flow.db.models import RbacToolGrant, RbacUser, RbacUserRole

ANONYMOUS = "anonymous"
ADMIN = "admin"


def _rbac_enabled(db: Session, tenant: str) -> bool:
    return db.query(RbacToolGrant).filter(RbacToolGrant.tenant_id == tenant).first() is not None


def get_user_roles(db: Session, tenant: str, user_id: Optional[str]) -> Set[str]:
    if not user_id:
        return set()
    user = (
        db.query(RbacUser)
        .filter(RbacUser.tenant_id == tenant, RbacUser.username == user_id)
        .first()
    )
    if not user:
        return set()
    rows = db.query(RbacUserRole).filter(RbacUserRole.user_id == user.id).all()
    return {r.role_code for r in rows}


def assert_tool_permitted(
    db: Session,
    tenant: str,
    server_id: int,
    tool_name: str,
    user_id: Optional[str],
) -> None:
    if not _rbac_enabled(db, tenant):
        return

    uid = user_id or ANONYMOUS
    roles = get_user_roles(db, tenant, uid)
    if ADMIN in roles:
        return
    if not roles:
        raise PermissionError(f"user '{uid}' has no role assigned")

    grants = (
        db.query(RbacToolGrant)
        .filter(
            RbacToolGrant.tenant_id == tenant,
            RbacToolGrant.tool_name == tool_name,
            RbacToolGrant.role_code.in_(roles),
        )
        .all()
    )
    for grant in grants:
        if grant.server_id is None or grant.server_id == server_id:
            return
    raise PermissionError(f"tool '{tool_name}' not permitted for user '{uid}'")
