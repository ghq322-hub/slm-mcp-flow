# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""本地账号密码哈希：PBKDF2-HMAC-SHA256。

说明：
- 用标准库实现，不引入 bcrypt/passlib 依赖，离线交付包无需额外 wheel；
- 存储格式 ``pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>``，迭代数随密码一起存，
  后续调高迭代数可平滑升级（旧密码仍按其记录的迭代数校验）；
- 校验用 ``hmac.compare_digest`` 做常量时间比较，避免时序侧信道。
"""
import hashlib
import hmac
import secrets

_ALGORITHM = "pbkdf2_sha256"
_ITERATIONS = 260_000


def hash_password(password: str, *, iterations: int = _ITERATIONS) -> str:
    if not password:
        raise ValueError("password must not be empty")
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("ascii"), iterations
    )
    return f"{_ALGORITHM}${iterations}${salt}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    """校验密码；存储值缺失/格式不对一律返回 False（不抛异常，避免探测）。"""
    if not password or not stored:
        return False
    try:
        algorithm, iterations, salt, expected = stored.split("$", 3)
        if algorithm != _ALGORITHM:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("ascii"), int(iterations)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), expected)