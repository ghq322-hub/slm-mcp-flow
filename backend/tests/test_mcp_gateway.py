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
