# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""SSO 身份映射扩展点：默认映射器、注册表回退与归一化身份测试。"""
import pytest

from slm_mcp_flow.config import settings
from slm_mcp_flow.security import sso
from slm_mcp_flow.security.sso import DefaultClaimsMapper, SSOIdentity


def setup_function(_):
    sso.clear_claims_mapper()


def teardown_function(_):
    sso.clear_claims_mapper()


def test_default_mapper_extracts_fields(monkeypatch):
    monkeypatch.setattr(settings, "OIDC_CLAIM_TENANT", "tenant")
    claims = {
        "sub": "u-1",
        "email": "u@example.com",
        "name": "张三",
        "roles": ["admin", "viewer"],
        "groups": ["dev"],
        "tenant": "acme",
    }
    identity = DefaultClaimsMapper().map(claims, settings)

    assert identity.sub == "u-1"
    assert identity.username == "u@example.com"
    assert identity.name == "张三"
    assert identity.email == "u@example.com"
    assert identity.roles == ["admin", "viewer"]
    assert identity.groups == ["dev"]
    assert identity.tenant == "acme"


def test_default_mapper_falls_back_to_sub(monkeypatch):
    monkeypatch.setattr(settings, "OIDC_CLAIM_TENANT", "")
    claims = {"sub": "u-2"}
    identity = DefaultClaimsMapper().map(claims, settings)

    assert identity.username == "u-2"
    assert identity.name == "u-2"
    assert identity.email is None
    assert identity.tenant == "default"
    assert identity.roles == []
    assert identity.groups == []


def test_claim_keys_are_configurable(monkeypatch):
    monkeypatch.setattr(settings, "OIDC_CLAIM_EMAIL", "mail")
    monkeypatch.setattr(settings, "OIDC_CLAIM_ROLES", "roles_claim")
    claims = {"sub": "u-3", "mail": "u3@example.com", "roles_claim": ["operator"]}
    identity = DefaultClaimsMapper().map(claims, settings)

    assert identity.email == "u3@example.com"
    assert identity.username == "u3@example.com"
    assert identity.roles == ["operator"]


def test_roles_groups_accept_comma_string():
    claims = {"sub": "u-4", "roles": "admin, viewer", "groups": "g1,g2"}
    identity = DefaultClaimsMapper().map(claims, settings)

    assert identity.roles == ["admin", "viewer"]
    assert identity.groups == ["g1", "g2"]


def test_session_claims_shape():
    identity = SSOIdentity(
        sub="u-5", username="u5@example.com", name="王五",
        tenant="acme", roles=["admin"], groups=["dev"], idp="https://idp",
    )
    claims = identity.to_session_claims()

    assert claims == {
        "sub": "u-5",
        "username": "u5@example.com",
        "name": "王五",
        "tenant": "acme",
        "roles": ["admin"],
        "groups": ["dev"],
        "idp": "https://idp",
    }


def test_registry_custom_mapper_overrides_default():
    class CustomMapper:
        name = "custom"

        def map(self, claims, settings):
            return SSOIdentity(sub="custom", username="custom", name="Custom", roles=["custom-role"])

    sso.register_claims_mapper(CustomMapper())
    assert isinstance(sso.get_claims_mapper(), CustomMapper)

    identity = sso.resolve_identity({"sub": "ignored"})
    assert identity.roles == ["custom-role"]


def test_registry_falls_back_to_default_when_cleared():
    assert isinstance(sso.get_claims_mapper(), DefaultClaimsMapper)
    sso.register_claims_mapper(object())  # 占位，随后清空
    sso.clear_claims_mapper()
    assert isinstance(sso.get_claims_mapper(), DefaultClaimsMapper)
