# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from slm_mcp_flow.agent_runtime.billing import calc_cost, sum_cost


def test_calc_cost_nonnegative():
    cost = calc_cost(1_000_000, 1_000_000)
    assert float(cost) > 0


def test_calc_cost_zero():
    assert calc_cost(0, 0) == "0.000000"


def test_sum_cost_decimal():
    assert sum_cost(["0.1", "0.2"]) == "0.300000"
    assert sum_cost([]) == "0.000000"
