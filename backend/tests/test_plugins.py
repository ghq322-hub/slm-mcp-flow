# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""插件体系：校验器链与成本策略注册表测试。"""
import pytest

from slm_mcp_flow.agent_runtime import plugins
from slm_mcp_flow.agent_runtime.billing import calc_cost
from slm_mcp_flow.agent_runtime.plugins import (
    DefaultCostStrategy,
    ValidationContext,
    register_cost_strategy,
    register_validator,
    run_validators,
)


def _ctx() -> ValidationContext:
    return ValidationContext(
        tenant_id="t1",
        server_id=1,
        tool_name="calc",
        user_id="u1",
        arguments={"x": 1},
        db=None,
    )


def setup_function(_):
    plugins.clear_validators()


def teardown_function(_):
    plugins._cost_strategies.clear()
    plugins._default_strategy = DefaultCostStrategy.name


def test_validator_chain_runs_in_registration_order_and_blocks():
    order = []

    class First:
        name = "first"

        def validate(self, ctx):
            order.append("first")

    class Second:
        name = "second"

        def validate(self, ctx):
            order.append("second")

    class Deny:
        name = "deny"

        def validate(self, ctx):
            raise PermissionError("denied")

    register_validator(First())
    register_validator(Second())
    run_validators([], _ctx())
    assert order == ["first", "second"]

    register_validator(Deny())
    with pytest.raises(PermissionError):
        run_validators([], _ctx())


def test_default_cost_strategy_matches_billing():
    # 1M 输入 * 0.8 + 1M 输出 * 2.0 = 2.8
    assert calc_cost(1_000_000, 1_000_000) == "2.800000"


def test_custom_cost_strategy_can_be_default():
    class FlatStrategy:
        name = "flat"

        def calc(self, prompt_tokens, completion_tokens, context=None):
            return "0.500000"

    register_cost_strategy(FlatStrategy(), default=True)
    try:
        assert plugins.get_cost_strategy().calc(10, 10) == "0.500000"
        assert calc_cost(10, 10) == "0.500000"
    finally:
        # 还原默认策略
        plugins._cost_strategies.clear()
        plugins._default_strategy = DefaultCostStrategy.name


def test_readonly_strategy_registry_lists():
    class Tiered:
        name = "tiered"

        def calc(self, prompt_tokens, completion_tokens, context=None):
            return "0.100000"

    # 未注册自定义策略：回退内置 default
    assert plugins.default_strategy_name() == "default"
    assert plugins.registered_cost_strategies() == []

    register_cost_strategy(Tiered(), default=True)
    assert plugins.default_strategy_name() == "tiered"
    assert plugins.registered_cost_strategies() == [{"name": "tiered", "default": True}]
