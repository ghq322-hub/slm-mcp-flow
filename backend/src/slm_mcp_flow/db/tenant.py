from fastapi import Request

DEFAULT_TENANT = "default"


def get_tenant_id(request: Request) -> str:
    """从请求头 X-Tenant-Id 解析租户，缺省为 default。"""
    return (request.headers.get("X-Tenant-Id") or DEFAULT_TENANT).strip() or DEFAULT_TENANT
