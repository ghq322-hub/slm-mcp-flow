# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""slm_mcp_flow_enterprise —— 企业版闭源扩展包骨架（参考占位）。

⚠️ 边界说明：
- 本目录是**对接骨架与占位**，不含任何商业增强实现；正式闭源包独立打包分发，
  不随开源仓库发布。
- 开源侧加载点见 `slm_mcp_flow.agent_runtime.enterprise`，约定导入名即 `slm_mcp_flow_enterprise`。
- 闭源包只允许调用开源侧公开 API（无下划线前缀），不得依赖其私有状态。

包内分区：
- `license`：授权校验占位（待接入真实签发/验签）。
- `sla`：企业级 SLA 保障实现位。
- `cluster`：高可用集群调度与故障转移实现位。
- `sso`：多 IdP / SCIM / 群组映射实现位。
- `support`：专属技术支持与工单对接实现位。
"""
from __future__ import annotations

from typing import Any, Optional

from slm_mcp_flow_enterprise.license import LicenseStatus, verify_license

__version__ = "0.3.0"

__all__ = ["LicenseStatus", "verify_license", "register"]


def register(app: Optional[Any] = None) -> None:
    """应用挂载钩子。

    由部署侧在 FastAPI 应用启动阶段显式调用（开源 `main.py` 不引用本包）。
    正式实现可在此：
    - 挂载企业版路由：``app.include_router(...)``；
    - 通过开源插件公开 API 注册自定义校验器 / 成本策略：
      ``slm_mcp_flow.agent_runtime.plugins.register_validator(...)`` /
      ``register_cost_strategy(...)``；
    - 初始化 SLA / 集群 / SSO / 支持增强模块并完成 License 校验。

    骨架阶段为空实现，不做任何注册。
    """
    return None
