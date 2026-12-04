# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""企业版增值包预留骨架。

开源仓库不包含任何闭源实现；本模块只做三件事：

1. 把 ``ENTERPRISE_*`` 配置开关映射为对外可探测的能力清单；
2. 提供可选闭源扩展包的加载点（约定包名 ``slm_mcp_flow_enterprise``），
   未安装时静默回退社区版，不阻断启动；
3. 暴露能力摘要，供健康/授权接口与前端展示开源版 / 企业版边界。

企业版闭源包可在其内部通过本模块的注册钩子挂载增强实现；
开源侧只保留探测与兜底，不内置商业逻辑。
"""
from __future__ import annotations

import importlib
from typing import Any, Dict, Optional

from slm_mcp_flow.config import settings
from slm_mcp_flow.utils.logger import logger

# 能力键 -> (配置字段, 说明)
_FEATURE_MAP: Dict[str, tuple[str, str]] = {
    "sla": ("ENTERPRISE_SLA", "企业级 SLA 保障等级与定制响应时效"),
    "ha_cluster": ("ENTERPRISE_HA_CLUSTER", "高可用集群：多副本调度、故障转移与状态复制"),
    "external_sso": ("ENTERPRISE_EXTERNAL_SSO", "外部 SSO 增强：多 IdP、SCIM 生命周期、群组映射"),
    "support_plan": ("ENTERPRISE_SUPPORT_PLAN", "专属技术支持档位（商业授权项）"),
}

# 约定的闭源扩展包名；未安装时走社区兜底。
_ENTERPRISE_PACKAGE = "slm_mcp_flow_enterprise"

_extension: Optional[Any] = None
_extension_loaded: bool = False


def is_enterprise_edition() -> bool:
    """是否声明加载企业版模块。"""
    return bool(settings.ENTERPRISE_EDITION)


def _feature_enabled(key: str) -> bool:
    field, _ = _FEATURE_MAP[key]
    value = getattr(settings, field)
    if key == "support_plan":
        return bool(str(value or "").strip())
    return bool(value)


def load_enterprise_extension() -> Optional[Any]:
    """尝试加载闭源扩展包；缺失或导入失败时返回 None（社区兜底）。

    结果缓存：进程内只探测一次。闭源包应在导入时完成自身钩子注册。
    """
    global _extension, _extension_loaded
    if _extension_loaded:
        return _extension

    _extension_loaded = True
    if not is_enterprise_edition():
        _extension = None
        return None

    try:
        _extension = importlib.import_module(_ENTERPRISE_PACKAGE)
        logger.info("enterprise_extension_loaded", package=_ENTERPRISE_PACKAGE)
    except ImportError:
        # 企业版开关打开但闭源包未随附：记录后回退社区版，不阻断主流程。
        logger.warning(
            "enterprise_extension_missing",
            package=_ENTERPRISE_PACKAGE,
            hint="企业版开关已开启但未安装闭源扩展包，当前按社区版能力运行",
        )
        _extension = None
    except Exception as e:  # 闭源包初始化异常不应拖垮服务
        logger.error("enterprise_extension_init_failed", error=str(e))
        _extension = None
    return _extension


def features_summary() -> Dict[str, Any]:
    """汇总当前能力状态，供接口与前端展示。"""
    extension = load_enterprise_extension()
    features: Dict[str, Dict[str, Any]] = {}
    for key, (field, desc) in _FEATURE_MAP.items():
        enabled = _feature_enabled(key)
        features[key] = {
            "enabled": enabled,
            "description": desc,
            "setting": field,
            "edition": "enterprise" if enabled else "open",
        }
    return {
        "edition": "enterprise" if is_enterprise_edition() else "community",
        "enterprise_extension_loaded": extension is not None,
        "enterprise_package": _ENTERPRISE_PACKAGE if extension else None,
        "features": features,
    }
