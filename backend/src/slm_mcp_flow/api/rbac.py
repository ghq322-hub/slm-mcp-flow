# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from slm_mcp_flow.config import settings
from slm_mcp_flow.db.models import RbacRole, RbacToolGrant, RbacUser, RbacUserRole
from slm_mcp_flow.db.session import get_db
from slm_mcp_flow.db.tenant import get_tenant_id
from slm_mcp_flow.security.password import hash_password

router = APIRouter(prefix="/rbac")

DEFAULT_ROLES = [
    ("admin", "管理员（全部工具权限）"),
    ("operator", "操作员"),
    ("viewer", "只读用户"),
]


def seed_default_roles(db: Session) -> None:
    if db.query(RbacRole).first() is not None:
        return
    for code, name in DEFAULT_ROLES:
        db.add(RbacRole(code=code, name=name))
    db.commit()


def seed_local_admin(db: Session) -> None:
    """首次启动时创建本地登录管理员（已存在同名用户则跳过，不覆盖已有口令）。"""
    if not settings.LOCAL_AUTH_ENABLED:
        return
    username = settings.LOCAL_ADMIN_USERNAME
    exists = (
        db.query(RbacUser)
        .filter(RbacUser.tenant_id == "default", RbacUser.username == username)
        .first()
    )
    if exists is not None:
        # 老库里由 RBAC 页创建的账号没有口令，补一个，便于演示直接登录
        if not exists.password_hash:
            exists.password_hash = hash_password(settings.LOCAL_ADMIN_PASSWORD)
            db.commit()
        return
    user = RbacUser(
        tenant_id="default",
        username=username,
        display_name="管理员",
        password_hash=hash_password(settings.LOCAL_ADMIN_PASSWORD),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.add(RbacUserRole(user_id=user.id, role_code="admin"))
    db.commit()


class UserCreate(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    display_name: Optional[str] = None
    # 可选：填了就允许该账号用密码登录（留空则只能走 SSO）
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class RoleAssign(BaseModel):
    roles: List[str] = Field(default_factory=list)


class GrantCreate(BaseModel):
    role_code: str
    server_id: Optional[int] = None
    tool_name: str = Field(..., min_length=1)


@router.get("/users")
def list_users(request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    users = db.query(RbacUser).filter(RbacUser.tenant_id == tenant).order_by(RbacUser.id.asc()).all()
    result = []
    for u in users:
        roles = [r.role_code for r in db.query(RbacUserRole).filter(RbacUserRole.user_id == u.id).all()]
        result.append({"id": u.id, "username": u.username, "display_name": u.display_name, "roles": roles})
    return result


@router.post("/users")
def create_user(body: UserCreate, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    exists = (
        db.query(RbacUser)
        .filter(RbacUser.tenant_id == tenant, RbacUser.username == body.username)
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="user already exists in this tenant")
    user = RbacUser(
        tenant_id=tenant,
        username=body.username,
        display_name=body.display_name,
        password_hash=hash_password(body.password) if body.password else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "password_login": bool(user.password_hash),
    }


@router.get("/roles")
def list_roles(db: Session = Depends(get_db)):
    seed_default_roles(db)
    return db.query(RbacRole).order_by(RbacRole.id.asc()).all()


@router.post("/users/{username}/roles")
def assign_roles(username: str, body: RoleAssign, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    user = (
        db.query(RbacUser)
        .filter(RbacUser.tenant_id == tenant, RbacUser.username == username)
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="user not found")
    db.query(RbacUserRole).filter(RbacUserRole.user_id == user.id).delete()
    for code in body.roles:
        db.add(RbacUserRole(user_id=user.id, role_code=code))
    db.commit()
    return {"username": username, "roles": body.roles}


@router.get("/grants")
def list_grants(request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    return (
        db.query(RbacToolGrant)
        .filter(RbacToolGrant.tenant_id == tenant)
        .order_by(RbacToolGrant.id.desc())
        .all()
    )


@router.post("/grants")
def create_grant(body: GrantCreate, request: Request, db: Session = Depends(get_db)):
    tenant = get_tenant_id(request)
    grant = RbacToolGrant(
        tenant_id=tenant,
        role_code=body.role_code,
        server_id=body.server_id,
        tool_name=body.tool_name,
    )
    db.add(grant)
    db.commit()
    db.refresh(grant)
    return grant
