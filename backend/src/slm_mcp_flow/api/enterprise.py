# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""企业版能力探测接口。"""
from fastapi import APIRouter

from slm_mcp_flow.agent_runtime.enterprise import features_summary

router = APIRouter(tags=["enterprise"])


@router.get("/enterprise/features")
def enterprise_features():
    """返回开源版 / 企业版能力开关与闭源扩展加载状态。"""
    return features_summary()
