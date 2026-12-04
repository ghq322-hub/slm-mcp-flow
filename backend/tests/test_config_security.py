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
