# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""License 授权校验占位（闭源包内部模块）。

⚠️ 本文件为骨架占位，**未接入真实签发与验签**。正式商业实现需对接：
- 授权凭证签发（主体、版本档位、有效期、机器/租户绑定）；
- 本地签名验签或在线授权校验服务；
- 过期/无效凭证的降级或阻断策略。

开源侧不引用本模块；仅闭源包内部调用。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class LicenseStatus:
    """授权校验结果。"""

    valid: bool
    reason: str
    subject: Optional[str]
    plan: Optional[str] = None


def verify_license(key: str, subject: Optional[str] = None) -> LicenseStatus:
    """校验 license key（占位实现）。

    当前规则仅做空值判断，不做签名/有效期/绑定校验：
    - 空 key：返回 ``missing_license_key``；
    - 非空 key：返回 ``license_verification_not_configured``（待接入真实验签）。

    正式实现应在此完成签名验签、有效期与主体绑定核对，并在无效时按
    商业策略降级为社区版能力或阻断企业版功能。
    """
    if not key or not key.strip():
        return LicenseStatus(valid=False, reason="missing_license_key", subject=subject)

    # TODO(enterprise): 接入真实授权签发/验签、有效期与主体绑定校验。
    return LicenseStatus(
        valid=False,
        reason="license_verification_not_configured",
        subject=subject,
    )
