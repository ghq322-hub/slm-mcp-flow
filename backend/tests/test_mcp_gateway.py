# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""Phase 1 基础测试占位：后续补充连接管理与脱敏单测。"""
from slm_mcp_flow.utils.security import sanitize


def test_sanitize_redacts_sensitive_keys():
    payload = {"password": "secret123", "api_key": "ak-xxx", "note": "hello"}
    out = sanitize(payload)
    assert out["password"] == "***redacted***"
    assert out["api_key"] == "***redacted***"
    assert out["note"] == "hello"


def test_sanitize_masks_phone():
    payload = {"contact": "call 13812345678 please"}
    out = sanitize(payload)
    assert "138****5678" in out["contact"]
