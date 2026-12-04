# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""外部 SSO 增强实现位（闭源占位，不随开源仓库交付）。

规划能力：
- 多 IdP 接入：按租户/邮箱域名选择身份提供方与对应凭证；
- SCIM 2.0 用户/群组生命周期同步（创建、更新、停用、删除）；
- 外部群组 -> 本地角色映射，以及首次登录自动建档。

对接契约（开源侧公开符号）：
- 映射器协议见 ``slm_mcp_flow.security.sso.ClaimsMapper``，归一化身份模型见 ``SSOIdentity``；
- 闭源包实现 ``map(claims, settings) -> SSOIdentity`` 后，在
  ``slm_mcp_flow_enterprise.register`` 内调用 ``slm_mcp_flow.security.sso.register_claims_mapper(...)``
  完成挂载；未注册自定义映射时，社区版回退 ``DefaultClaimsMapper``。

⚠️ 本文件为骨架占位，不含任何商业实现；正式实现随私有闭源包交付。
"""
from __future__ import annotations

from typing import Any, Dict, Optional


class EnterpriseSSOMapper:
    """闭源 ClaimsMapper 占位：对外签名对齐开源 ``ClaimsMapper`` 协议。

    正式实现应在 ``map`` 内完成多 IdP 识别、群组->角色映射与身份补全，
    返回归一化的 ``SSOIdentity``；当前占位不做任何解析。
    """

    name = "enterprise-sso"

    def map(self, claims: Dict[str, Any], settings: Any) -> Any:
        """返回归一化身份（占位直接抛 NotImplementedError）。"""
        raise NotImplementedError(
            "enterprise SSO mapper is delivered in the closed-source package"
        )


# 预留：SCIM 生命周期处理器位（用户/群组 provisioning），正式实现随闭源包交付。
ScimProvisioner: Optional[Any] = None
