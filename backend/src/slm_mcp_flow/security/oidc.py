# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""OIDC 身份源公开扩展点：社区版单 issuer，企业版多 IdP。

边界说明
--------
- 社区版从 ``OIDC_*`` 环境变量读**一套** OIDC 配置，登录流程写在 ``api/auth.py``。
- 闭源包通过 :func:`register_oidc_provider_resolver` 注册一个解析器，把「哪个用户该走
  哪个 IdP」这件事接管掉；``api/auth.py`` 在注册后改为按 :class:`OidcProvider` 描述
  完成授权跳转与授权码交换，未注册时行为与原先完全一致。
- 本模块只定义数据结构与注册表，不含任何厂商特定逻辑；discovery 文档按 issuer 懒加载，
  避免企业侧为了拿 endpoint 自己再写一遍缓存。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

import httpx


class OidcProviderError(RuntimeError):
    """身份源不可用（配置缺失、discovery 拉取失败等）。"""


@dataclass
class OidcProvider:
    """一个可登录的身份源。

    ``authorization_endpoint`` / ``token_endpoint`` / ``jwks_uri`` 允许留空，
    留空时由 :func:`fill_provider_endpoints` 按 ``issuer`` 拉 discovery 补齐。
    """

    id: str
    issuer: str
    client_id: str
    client_secret: Optional[str] = None
    name: str = ""
    authorization_endpoint: str = ""
    token_endpoint: str = ""
    jwks_uri: str = ""
    userinfo_endpoint: str = ""
    scopes: str = "openid email profile"
    #: ``client_secret_post``（默认，secret 放表单）或 ``client_secret_basic``
    token_auth_method: str = "client_secret_post"
    verify_signature: bool = True
    extra_auth_params: Dict[str, str] = field(default_factory=dict)

    def to_public(self) -> Dict[str, Any]:
        """登录页需要的元数据；不含 secret 与端点细节。"""
        return {
            "id": self.id,
            "name": self.name or self.id,
            "issuer": self.issuer,
            "login_url": f"/api/auth/oidc/login?idp={self.id}",
        }


@runtime_checkable
class OidcProviderResolver(Protocol):
    """身份源解析协议（闭源包实现并注册）。"""

    def list_providers(self) -> List[OidcProvider]:
        """所有**可用**身份源，按展示顺序返回。"""
        ...

    def resolve(self, *, idp_id: Optional[str] = None, email: Optional[str] = None) -> Optional[OidcProvider]:
        """按显式 id 或邮箱域名解析身份源；解析不出返回 None，不做兜底猜测。"""
        ...


_resolver: Optional[OidcProviderResolver] = None


def register_oidc_provider_resolver(resolver: Optional[OidcProviderResolver]) -> None:
    """注册多 IdP 解析器；传 None 等价于 :func:`clear_oidc_provider_resolver`。"""
    global _resolver
    _resolver = resolver


def get_oidc_provider_resolver() -> Optional[OidcProviderResolver]:
    """当前注册的解析器；未注册返回 None（社区版走单 issuer）。"""
    return _resolver


def clear_oidc_provider_resolver() -> None:
    global _resolver
    _resolver = None


_discovery_cache: Dict[str, Dict[str, Any]] = {}


async def fill_provider_endpoints(provider: OidcProvider) -> OidcProvider:
    """补齐 provider 缺失的端点（按 issuer 拉 ``.well-known``，进程内缓存）。

    只补空字段，不覆盖显式配置——客户常把 issuer 指向内网别名，
    而 discovery 里的端点写的是公网域名，此时应信任客户显式给的值。
    """
    if provider.authorization_endpoint and provider.token_endpoint:
        return provider
    issuer = provider.issuer.rstrip("/")
    discovery = _discovery_cache.get(issuer)
    if discovery is None:
        url = f"{issuer}/.well-known/openid-configuration"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                discovery = resp.json()
        except Exception as exc:  # 网络/格式问题一律归一，调用方转 502
            raise OidcProviderError(f"failed to load discovery for '{provider.id}': {exc}") from exc
        _discovery_cache[issuer] = discovery
    provider.authorization_endpoint = provider.authorization_endpoint or discovery.get("authorization_endpoint", "")
    provider.token_endpoint = provider.token_endpoint or discovery.get("token_endpoint", "")
    provider.jwks_uri = provider.jwks_uri or discovery.get("jwks_uri", "")
    provider.userinfo_endpoint = provider.userinfo_endpoint or discovery.get("userinfo_endpoint", "")
    if not provider.authorization_endpoint or not provider.token_endpoint:
        raise OidcProviderError(f"discovery for '{provider.id}' has no authorization/token endpoint")
    return provider