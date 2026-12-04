# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""审计落库前的敏感字段脱敏测试：敏感键掩码、手机号/身份证掩码、递归处理。"""
from slm_mcp_flow.utils.security import mask_value, sanitize


def test_sensitive_keys_are_redacted_case_insensitive():
    payload = {
        "password": "p@ssw0rd",
        "Password": "also-secret",
        "secret": "s3cr3t",
        "api_key": "ak-123",
        "apikey": "ak-456",
        "token": "jwt-abc",
        "authorization": "Bearer xyz",
        "access_key": "ak-789",
        "private_key": "-----BEGIN PRIVATE KEY-----",
        "username": "alice",
    }
    out = sanitize(payload)
    for key in (
        "password",
        "Password",
        "secret",
        "api_key",
        "apikey",
        "token",
        "authorization",
        "access_key",
        "private_key",
    ):
        assert out[key] == "***redacted***"
    assert out["username"] == "alice"


def test_phone_number_is_masked():
    text = "联系电话 13812345678 请回复"
    assert mask_value(text) == "联系电话 138****5678 请回复"


def test_id_card_number_is_masked():
    text = "证件 110101199001011234 备案"
    assert mask_value(text) == "证件 1101**********1234 备案"


def test_sanitize_recurses_into_nested_dicts_and_lists():
    payload = {
        "arguments": {
            "token": "leaked-jwt",
            "nested": {"api_key": "ak-xyz", "note": "ok"},
        },
        "history": [{"secret": "s1"}, {"message": "hi"}],
    }
    out = sanitize(payload)
    assert out["arguments"]["token"] == "***redacted***"
    assert out["arguments"]["nested"]["api_key"] == "***redacted***"
    assert out["arguments"]["nested"]["note"] == "ok"
    assert out["history"][0]["secret"] == "***redacted***"
    assert out["history"][1]["message"] == "hi"


def test_non_sensitive_string_is_preserved():
    assert mask_value("普通业务文本，不含敏感信息") == "普通业务文本，不含敏感信息"


def test_error_text_with_phone_is_masked():
    # 异常消息回传路径：手机号等 PII 不应明文进入审计 error 字段
    err = "调用失败，联系 13998765432"
    assert mask_value(err) == "调用失败，联系 139****5432"
