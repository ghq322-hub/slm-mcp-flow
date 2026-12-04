# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""可扩展插件体系：自定义工具校验器 + 自定义成本策略。

校验器（ToolValidator）：
- 在工具调用前按注册顺序执行；任一校验器抛出 PermissionError / ValueError 即拒绝调用。
- 内置白名单、RBAC 校验由 ToolProxy 组装进链；企业/租户可通过 ``register_validator``
  挂载自定义校验规则（如参数脱敏、来源限制、合规审计钩子）。

成本策略（CostStrategy）：
- 计价策略可插拔；默认策略按全局输入/输出单价计算。企业版可注册分级定价、按工具加价、
  包月抵扣等自定义策略，``register_cost_strategy(..., default=True)`` 设为默认。
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

from slm_mcp_flow.config import settings


# ---------- 校验器 ----------


@dataclass
class ValidationContext:
    """工具调用前的校验上下文。"""

    tenant_id: str
    server_id: int
    tool_name: str
    user_id: Optional[str]
    arguments: Dict[str, Any]
    db: Any  # sqlalchemy.orm.Session


@runtime_checkable
class ToolValidator(Protocol):
    name: str

    def validate(self, ctx: ValidationContext) -> None:
        """校验不通过抛 PermissionError 或 ValueError；通过则正常返回。"""
        ...


_validators: List[ToolValidator] = []


def register_validator(validator: ToolValidator) -> None:
    """注册一个全局自定义校验器，后续每次工具调用按注册顺序执行。"""
    _validators.append(validator)


def registered_validators() -> List[ToolValidator]:
    return list(_validators)


def clear_validators() -> None:
    _validators.clear()


def run_validators(
    builtin: List[ToolValidator], ctx: ValidationContext
) -> None:
    """依次执行内置校验器与全局注册的自定义校验器。"""
    for validator in [*builtin, *_validators]:
        validator.validate(ctx)


# ---------- 成本策略 ----------


@runtime_checkable
class CostStrategy(Protocol):
    name: str

    def calc(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """返回十进制成本字符串，保留 6 位小数，避免浮点误差。"""
        ...


class DefaultCostStrategy:
    """默认计价：按全局每百万 token 输入/输出单价计算。"""

    name = "default"

    def calc(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        pin = (
            Decimal(str(prompt_tokens or 0)) / Decimal(1_000_000)
            * Decimal(str(settings.PRICE_INPUT_PER_M))
        )
        pout = (
            Decimal(str(completion_tokens or 0)) / Decimal(1_000_000)
            * Decimal(str(settings.PRICE_OUTPUT_PER_M))
        )
        return str((pin + pout).quantize(Decimal("0.000001")))


_cost_strategies: Dict[str, CostStrategy] = {}
_default_strategy: str = DefaultCostStrategy.name


def register_cost_strategy(strategy: CostStrategy, default: bool = False) -> None:
    """注册成本策略；default=True 时设为默认计价策略。"""
    _cost_strategies[strategy.name] = strategy
    if default:
        global _default_strategy
        _default_strategy = strategy.name


def get_cost_strategy(name: Optional[str] = None) -> CostStrategy:
    """按名取策略；缺省取默认策略，未注册回退内置 DefaultCostStrategy。"""
    if not _cost_strategies:
        return DefaultCostStrategy()
    return _cost_strategies.get(name or _default_strategy, DefaultCostStrategy())


def registered_cost_strategies() -> List[Dict[str, Any]]:
    """只读列出已注册的自定义成本策略及默认标记（供观测接口展示）。"""
    return [
        {"name": strategy.name, "default": strategy.name == _default_strategy}
        for strategy in _cost_strategies.values()
    ]


def default_strategy_name() -> str:
    """当前生效的默认成本策略名；未注册自定义策略时为内置 default。"""
    return _default_strategy if _cost_strategies else DefaultCostStrategy.name
