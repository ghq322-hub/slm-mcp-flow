# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from fastapi import Request

DEFAULT_TENANT = "default"


def get_tenant_id(request: Request) -> str:
    """从请求头 X-Tenant-Id 解析租户，缺省为 default。"""
    return (request.headers.get("X-Tenant-Id") or DEFAULT_TENANT).strip() or DEFAULT_TENANT
