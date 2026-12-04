# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""敏感字段脱敏：审计日志落库前对入参/出参做掩码处理。"""
import re
from typing import Any

_PATTERNS = {
    "phone": re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)"),
    "id_card": re.compile(r"(?<!\d)(\d{17}[\dXx])(?!\d)"),
}

_SENSITIVE_KEYS = {"password", "passwd", "secret", "api_key", "apikey", "token", "authorization", "access_key", "private_key"}


def mask_value(value: str) -> str:
    value = _PATTERNS["phone"].sub(lambda m: m.group(1)[:3] + "****" + m.group(1)[-4:], value)
    value = _PATTERNS["id_card"].sub(lambda m: m.group(1)[:4] + "**********" + m.group(1)[-4:], value)
    return value


def _walk(obj: Any) -> Any:
    if isinstance(obj, dict):
        masked: dict[str, Any] = {}
        for k, v in obj.items():
            if k.lower() in _SENSITIVE_KEYS:
                masked[k] = "***redacted***"
            else:
                masked[k] = _walk(v)
        return masked
    if isinstance(obj, list):
        return [_walk(v) for v in obj]
    if isinstance(obj, str):
        return mask_value(obj)
    return obj


def sanitize(payload: Any) -> Any:
    """递归脱敏，保证敏感内容不明文进入 audit 表。"""
    try:
        return _walk(payload)
    except Exception:
        return {"sanitize_error": True}
