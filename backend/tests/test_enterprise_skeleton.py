# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""闭源包骨架占位校验：确保包可导入、钩子为空实现、license 占位行为正确。

隔离约定：本测试临时把 ``enterprise/`` 加入 ``sys.path``，结束后立即移除路径
并卸载已缓存的 ``slm_mcp_flow_enterprise`` 模块，避免污染同进程内"闭源包缺失兜底"测试。
"""
import importlib
import sys
from pathlib import Path

import pytest

# enterprise/ 目录在后端源码树之外，测试时显式加入导入路径
_ENTERPRISE_DIR = Path(__file__).resolve().parents[2] / "enterprise"


def _purge_enterprise_modules() -> None:
    for key in [k for k in sys.modules if k == "slm_mcp_flow_enterprise" or k.startswith("slm_mcp_flow_enterprise.")]:
        sys.modules.pop(key, None)


@pytest.fixture(autouse=True)
def _isolated_enterprise_path():
    inserted = str(_ENTERPRISE_DIR) not in sys.path
    if inserted:
        sys.path.insert(0, str(_ENTERPRISE_DIR))
    _purge_enterprise_modules()
    try:
        yield
    finally:
        if inserted:
            sys.path.remove(str(_ENTERPRISE_DIR))
        _purge_enterprise_modules()


def test_skeleton_package_imports_and_registers():
    pkg = importlib.import_module("slm_mcp_flow_enterprise")
    assert pkg.__version__ == "0.3.0"
    # 空钩子：不传 app 也不抛错
    assert pkg.register(None) is None


def test_license_placeholder_reports_missing_and_unconfigured():
    pkg = importlib.import_module("slm_mcp_flow_enterprise")

    missing = pkg.verify_license("", subject="acme")
    assert missing.valid is False
    assert missing.reason == "missing_license_key"

    placeholder = pkg.verify_license("some-key", subject="acme")
    assert placeholder.valid is False
    assert placeholder.reason == "license_verification_not_configured"
