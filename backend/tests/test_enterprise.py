# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""企业版预留骨架：开关映射与闭源包缺失兜底测试。"""
import sys
from pathlib import Path

import slm_mcp_flow.agent_runtime.enterprise as ent
from slm_mcp_flow.config import settings

_ENTERPRISE_DIR = Path(__file__).resolve().parents[2] / "enterprise"


def _purge_closed_source_package() -> None:
    """隔离闭源包：从导入路径与模块缓存中移除，确保按'未安装'兜底。"""
    path = str(_ENTERPRISE_DIR)
    if path in sys.path:
        sys.path.remove(path)
    for key in [k for k in sys.modules if k == "slm_mcp_flow_enterprise" or k.startswith("slm_mcp_flow_enterprise.")]:
        sys.modules.pop(key, None)


def _reset():
    ent._extension = None
    ent._extension_loaded = False


def setup_function(_):
    _reset()


def teardown_function(_):
    # 还原默认社区版配置
    settings.ENTERPRISE_EDITION = False
    settings.ENTERPRISE_SLA = False
    settings.ENTERPRISE_HA_CLUSTER = False
    settings.ENTERPRISE_EXTERNAL_SSO = False
    settings.ENTERPRISE_SUPPORT_PLAN = ""
    _reset()


def test_default_community_edition(monkeypatch):
    monkeypatch.setattr(settings, "ENTERPRISE_EDITION", False)
    summary = ent.features_summary()

    assert summary["edition"] == "community"
    assert summary["enterprise_extension_loaded"] is False
    assert summary["enterprise_package"] is None
    for key in ("sla", "ha_cluster", "external_sso", "support_plan"):
        assert summary["features"][key]["enabled"] is False
        assert summary["features"][key]["edition"] == "open"


def test_enabled_features_map_to_enterprise(monkeypatch):
    monkeypatch.setattr(settings, "ENTERPRISE_EDITION", True)
    monkeypatch.setattr(settings, "ENTERPRISE_SLA", True)
    monkeypatch.setattr(settings, "ENTERPRISE_HA_CLUSTER", True)
    monkeypatch.setattr(settings, "ENTERPRISE_SUPPORT_PLAN", "premium")

    summary = ent.features_summary()
    assert summary["edition"] == "enterprise"
    assert summary["features"]["sla"]["enabled"] is True
    assert summary["features"]["ha_cluster"]["enabled"] is True
    assert summary["features"]["external_sso"]["enabled"] is False
    assert summary["features"]["support_plan"]["enabled"] is True
    assert summary["features"]["support_plan"]["edition"] == "enterprise"


def test_missing_closed_source_package_falls_back(monkeypatch):
    monkeypatch.setattr(settings, "ENTERPRISE_EDITION", True)
    _purge_closed_source_package()
    # 约定包 slm_mcp_flow_enterprise 在开源环境必然缺失，应静默回退 None，不抛异常
    assert ent.load_enterprise_extension() is None
    summary = ent.features_summary()
    assert summary["enterprise_extension_loaded"] is False
