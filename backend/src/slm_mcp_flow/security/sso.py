# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""SSO 身份映射公开扩展点：社区版默认实现 + 企业闭源包挂载契约。

边界说明
--------
- 社区版只提供「外部 claims -> 归一化身份 :class:`SSOIdentity`」的默认映射；
  多 IdP 配置、SCIM 账号生命周期、群组->角色映射等增强实现随企业版闭源包交付。
- 闭源包在导入时通过 :func:`register_claims_mapper` 注册自定义映射器；
  未注册时回退内置 :class:`DefaultClaimsMapper`。
- 本模块只依赖公开协议与配置项，不引用其他模块的内部私有状态。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

from slm_mcp_flow.config import settings


@dataclass
class SSOIdentity:
    """归一化后的登录身份，字段与内部会话 claims 对齐。"""

    sub: str
    username: str
    name: str
    email: Optional[str] = None
    tenant: str = "default"
    roles: List[str] = field(default_factory=list)
    groups: List[str] = field(default_factory=list)
    idp: str = ""

    def to_session_claims(self) -> Dict[str, Any]:
        """转换为内部会话记录（供 Redis 会话与 JWT claims 使用）。"""
        return {
            "sub": self.sub,
            "username": self.username,
            "name": self.name,
            "tenant": self.tenant,
            "roles": list(self.roles),
            "groups": list(self.groups),
            "idp": self.idp,
        }


@runtime_checkable
class ClaimsMapper(Protocol):
    """外部 claims 映射协议（闭源包可实现并注册）。"""

    name: str

    def map(self, claims: Dict[str, Any], settings: Any) -> SSOIdentity:
        """把 IdP 返回的 claims 归一化为 :class:`SSOIdentity`。"""
        ...


def _first(claims: Dict[str, Any], key: str) -> Optional[str]:
    """取 claim 的首个非空字符串值；key 为空或缺失返回 None。"""
    if not key:
        return None
    value = claims.get(key)
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list) and value:
        first = value[0]
        return str(first).strip() or None
    return None


def _as_list(value: Any) -> List[str]:
    """把 claim 值规整为字符串列表；支持列表、逗号分隔字符串、单值。"""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return [str(value).strip()] if str(value).strip() else []


class DefaultClaimsMapper:
    """社区版默认映射：按配置的 claim 名提取身份、角色、群组与租户。"""

    name = "default"

    def map(self, claims: Dict[str, Any], settings: Any) -> SSOIdentity:
        sub = _first(claims, settings.OIDC_CLAIM_SUB) or _first(claims, "sub") or "oidc-user"
        email = _first(claims, settings.OIDC_CLAIM_EMAIL)
        name = _first(claims, settings.OIDC_CLAIM_NAME) or email or sub
        username = email or sub
        roles = _as_list(claims.get(settings.OIDC_CLAIM_ROLES))
        groups = _as_list(claims.get(settings.OIDC_CLAIM_GROUPS))

        if settings.OIDC_CLAIM_TENANT:
            tenant = _first(claims, settings.OIDC_CLAIM_TENANT) or "default"
        else:
            tenant = "default"

        return SSOIdentity(
            sub=sub,
            username=username,
            name=name,
            email=email,
            tenant=tenant,
            roles=roles,
            groups=groups,
        )


# ---------- 注册表（闭源包挂载点） ----------

_mapper: Optional[ClaimsMapper] = None


def register_claims_mapper(mapper: ClaimsMapper) -> None:
    """注册全局自定义 claims 映射器；后注册者覆盖先前注册。"""
    global _mapper
    _mapper = mapper


def get_claims_mapper() -> ClaimsMapper:
    """当前生效的映射器；未注册自定义映射时回退内置默认实现。"""
    return _mapper or DefaultClaimsMapper()


def clear_claims_mapper() -> None:
    """清空已注册的自定义映射器（测试隔离用）。"""
    global _mapper
    _mapper = None


def resolve_identity(claims: Dict[str, Any]) -> SSOIdentity:
    """用当前生效的映射器把 claims 归一化为身份。"""
    return get_claims_mapper().map(claims, settings)
