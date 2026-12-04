# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""租户解析测试：请求头优先，缺省/空白回落到 default。"""
from types import SimpleNamespace

from slm_mcp_flow.db.tenant import DEFAULT_TENANT, get_tenant_id


def _request(headers):
    return SimpleNamespace(headers=headers)


def test_tenant_id_from_header():
    req = _request({"X-Tenant-Id": "acme"})
    assert get_tenant_id(req) == "acme"


def test_missing_header_falls_back_to_default():
    assert get_tenant_id(_request({})) == DEFAULT_TENANT


def test_blank_header_falls_back_to_default():
    req = _request({"X-Tenant-Id": "   "})
    assert get_tenant_id(req) == DEFAULT_TENANT


def test_header_is_stripped():
    req = _request({"X-Tenant-Id": "  globex  "})
    assert get_tenant_id(req) == "globex"
