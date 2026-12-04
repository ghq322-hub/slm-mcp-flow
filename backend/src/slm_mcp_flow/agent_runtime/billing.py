# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from decimal import Decimal
from typing import Optional

from slm_mcp_flow.agent_runtime.plugins import get_cost_strategy


def calc_cost(
    prompt_tokens: int,
    completion_tokens: int,
    context: Optional[dict] = None,
) -> str:
    """按注册的成本策略计算成本，返回十进制字符串，避免浮点误差。

    未注册自定义策略时使用默认全局单价策略。
    """
    return get_cost_strategy().calc(prompt_tokens, completion_tokens, context)


def sum_cost(values: list[str]) -> str:
    total = Decimal("0")
    for v in values:
        try:
            total += Decimal(str(v or "0"))
        except Exception:
            continue
    return str(total.quantize(Decimal("0.000001")))
