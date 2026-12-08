# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""配置安全默认值：JWT 默认密钥识别与 CORS 来源解析测试。"""
from slm_mcp_flow.config import DEV_DEFAULT_JWT_SECRET, settings


def test_default_jwt_secret_is_flagged_as_insecure():
    assert settings.JWT_SECRET == DEV_DEFAULT_JWT_SECRET
    assert settings.using_default_jwt_secret is True


def test_custom_jwt_secret_not_flagged(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", "a-strong-random-secret-at-least-32-bytes-long")
    assert settings.using_default_jwt_secret is False


def test_cors_origin_list_parses_comma_separated(monkeypatch):
    monkeypatch.setattr(
        settings, "CORS_ORIGINS", "https://app.example.com, https://admin.example.com"
    )
    assert settings.cors_origin_list == [
        "https://app.example.com",
        "https://admin.example.com",
    ]


def _set_production_compliant(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "JWT_SECRET", "a-strong-random-secret-at-least-32-bytes-long")
    monkeypatch.setattr(settings, "ANONYMOUS_ALLOWED", False)
    monkeypatch.setattr(settings, "CORS_ORIGINS", "https://app.example.com")
    monkeypatch.setattr(settings, "OIDC_ENABLED", True)
    monkeypatch.setattr(settings, "OIDC_VERIFY_SIGNATURE", True)
    # 生产基线走 OIDC，不启用本地口令登录
    monkeypatch.setattr(settings, "LOCAL_AUTH_ENABLED", False)


def test_development_returns_no_violations():
    assert settings.is_production is False
    assert settings.security_violations() == []


def test_production_flags_placeholder_secret(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "JWT_SECRET", DEV_DEFAULT_JWT_SECRET)
    assert any("JWT_SECRET" in p for p in settings.security_violations())


def test_production_flags_anonymous(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "ANONYMOUS_ALLOWED", True)
    assert any("匿名" in p for p in settings.security_violations())


def test_production_flags_wildcard_cors(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "CORS_ORIGINS", "*")
    assert settings.cors_allows_wildcard is True
    assert any("CORS" in p for p in settings.security_violations())


def test_production_flags_oidc_disabled_and_verify_off(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "OIDC_ENABLED", False)
    monkeypatch.setattr(settings, "OIDC_VERIFY_SIGNATURE", False)
    problems = settings.security_violations()
    assert any("OIDC" in p for p in problems)
    assert any("验签" in p for p in problems)


def test_production_compliant_has_no_violations(monkeypatch):
    _set_production_compliant(monkeypatch)
    assert settings.is_production is True
    assert settings.security_violations() == []


def test_production_flags_default_local_admin_password(monkeypatch):
    """开了本地登录却仍用默认口令，生产必须拦住。"""
    _set_production_compliant(monkeypatch)
    monkeypatch.setattr(settings, "LOCAL_AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "LOCAL_ADMIN_PASSWORD", "admin123")
    assert any("LOCAL_ADMIN_PASSWORD" in p for p in settings.security_violations())

    monkeypatch.setattr(settings, "LOCAL_ADMIN_PASSWORD", "a-strong-rotated-password")
    assert not any("LOCAL_ADMIN_PASSWORD" in p for p in settings.security_violations())
