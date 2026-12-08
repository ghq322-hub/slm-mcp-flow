# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""本地账号密码：哈希与校验单元测试。"""
from slm_mcp_flow.security.password import hash_password, verify_password


def test_hash_roundtrip():
    stored = hash_password("admin123")
    assert stored.startswith("pbkdf2_sha256$")
    assert "admin123" not in stored  # 不落地明文
    assert verify_password("admin123", stored) is True


def test_wrong_password_rejected():
    stored = hash_password("admin123")
    assert verify_password("admin124", stored) is False


def test_same_password_produces_different_hashes():
    """每次生成随机盐，同一口令的存储值必须不同（防彩虹表）。"""
    assert hash_password("admin123") != hash_password("admin123")


def test_missing_or_malformed_hash_is_rejected():
    assert verify_password("admin123", None) is False
    assert verify_password("admin123", "") is False
    assert verify_password("admin123", "plaintext") is False
    assert verify_password("admin123", "bcrypt$x$y$z") is False
    assert verify_password("", hash_password("admin123")) is False


def test_iterations_are_stored_with_hash():
    stored = hash_password("admin123", iterations=1000)
    assert stored.split("$")[1] == "1000"
    assert verify_password("admin123", stored) is True