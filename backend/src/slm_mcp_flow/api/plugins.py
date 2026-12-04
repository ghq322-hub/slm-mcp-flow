# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""插件注册表只读观测接口。

自定义校验器与成本策略为代码级扩展（实现 Protocol 后在启动时注册），
本接口仅展示当前进程内已注册项，不提供在线动态写入。
"""
from fastapi import APIRouter

from slm_mcp_flow.agent_runtime.plugins import (
    default_strategy_name,
    registered_cost_strategies,
    registered_validators,
)

router = APIRouter(tags=["plugins"])


@router.get("/plugins")
def list_plugins():
    return {
        "validators": [{"name": getattr(v, "name", type(v).__name__)} for v in registered_validators()],
        "cost_strategies": registered_cost_strategies(),
        "default_strategy": default_strategy_name(),
    }
