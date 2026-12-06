# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""跨副本工具调用转发（可选，默认关闭）。

背景
----
MCP 连接（stdio/SSE 会话）绑定在建立它的进程上。多副本部署时请求被负载均衡分到别的副本，
只能得到 ``MCP server not connected``——能看见失败，看不出原因。0.4.0 起路由器会告知
"连接在哪个副本"（409 + ``X-MCP-Owner-Endpoint``），但调用方要自己重试到那个副本，
对客户端不友好，也把内部拓扑暴露给了外部。

本模块做的是"网关内部直接转发"：持有连接判断、目标端点、超时与降级都在网关里完成，
调用方看不到 409。

为什么默认关闭
--------------
1. 副本之间必须先网络可达（K8s 里通常是 Service 内部域名），社区版单实例部署没有这个前提；
2. 内部转发端点必须鉴权（共享 token），否则等于给攻击者一个"免鉴权执行工具"的入口；
3. 转发把一次调用的链路从"一跳"变成"两跳"，延迟与失败面都变大——应该由运维显式开启。

安全设计
--------
- ``MCP_FORWARD_TOKEN`` 为空时一律视为未启用，不提供"无 token 也放行"的分支；
- token 用 ``secrets.compare_digest`` 比较，避免计时侧信道；
- 内部端点只执行**本副本持有的连接**，不持有就返回 409，不做二次转发（防环）；
- ``MCP_FORWARD_ALLOWED_HOSTS`` 可限定可转发主机，防止注册表被污染后打到任意地址；
- 转发失败一律回退到原来的 409 语义，不静默降级成"调用成功但没结果"。
"""
from __future__ import annotations

import os
import secrets
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import httpx

from slm_mcp_flow.utils.logger import logger

ENV_ENABLED = "MCP_FORWARD_ENABLED"
ENV_TOKEN = "MCP_FORWARD_TOKEN"
ENV_TIMEOUT = "MCP_FORWARD_TIMEOUT"
ENV_MAX_HOPS = "MCP_FORWARD_MAX_HOPS"
ENV_ALLOWED_HOSTS = "MCP_FORWARD_ALLOWED_HOSTS"

FORWARD_PATH = "/api/internal/mcp/forward"
HEADER_TOKEN = "X-MCP-Forward-Token"
HEADER_HOPS = "X-MCP-Forward-Hops"

_TRUTHY = ("1", "true", "yes", "on")


@dataclass(frozen=True)
class ForwardConfig:
    enabled: bool
    token: str
    timeout: float
    max_hops: int
    allowed_hosts: tuple[str, ...]

    def host_allowed(self, endpoint: str) -> bool:
        if not self.allowed_hosts:
            return True
        host = (urlparse(endpoint).hostname or "").lower()
        return host in self.allowed_hosts


def forward_config() -> ForwardConfig:
    """每次读环境变量（测试可 monkeypatch，运维改配置重启即生效）。"""
    raw_flag = (os.getenv(ENV_ENABLED) or "").strip().lower()
    token = (os.getenv(ENV_TOKEN) or "").strip()
    try:
        timeout = float(os.getenv(ENV_TIMEOUT) or 30)
    except ValueError:
        timeout = 30.0
    try:
        max_hops = int(os.getenv(ENV_MAX_HOPS) or 1)
    except ValueError:
        max_hops = 1
    hosts = tuple(
        h.strip().lower() for h in (os.getenv(ENV_ALLOWED_HOSTS) or "").split(",") if h.strip()
    )
    # 显式开启但没给 token：不启用。宁可退回 409，也不要开一个免鉴权的执行入口。
    enabled = raw_flag in _TRUTHY and bool(token)
    if raw_flag in _TRUTHY and not token:
        logger.warning("mcp_forward_disabled", reason="missing_token", needed=ENV_TOKEN)
    return ForwardConfig(
        enabled=enabled,
        token=token,
        timeout=max(1.0, timeout),
        max_hops=max(1, max_hops),
        allowed_hosts=hosts,
    )


def token_matches(expected: str, provided: Optional[str]) -> bool:
    if not expected or not provided:
        return False
    return secrets.compare_digest(expected, provided)


class ForwardError(RuntimeError):
    """转发失败（网络、超时、对端拒绝）。"""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


async def forward_tool_call(
    owner_endpoint: str,
    *,
    server_id: int,
    tool: str = "",
    arguments: Optional[Dict[str, Any]] = None,
    user_id: Optional[str] = None,
    request_id: Optional[str] = None,
    hops: int = 0,
    op: str = "call",
    config: Optional[ForwardConfig] = None,
) -> Any:
    """把一次工具调用转给持有连接的副本，返回它的 ``result``。

    契约：对端返回 ``{"ok": true, "result": ...}``；其余情况一律抛 :class:`ForwardError`，
    由调用方决定是否回退 409。**不在这里吞异常**——静默失败比明确报错更难排查。
    """
    cfg = config or forward_config()
    if not cfg.enabled:
        raise ForwardError("disabled")
    if not cfg.host_allowed(owner_endpoint):
        raise ForwardError("host_not_allowed", f"endpoint '{owner_endpoint}' is not in {ENV_ALLOWED_HOSTS}")

    url = owner_endpoint.rstrip("/") + FORWARD_PATH
    payload = {
        "op": op,
        "server_id": server_id,
        "tool": tool,
        "arguments": arguments or {},
        "user_id": user_id,
        "request_id": request_id,
        "hops": hops + 1,
    }
    headers = {HEADER_TOKEN: cfg.token, HEADER_HOPS: str(hops + 1)}
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=cfg.timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException as exc:
        raise ForwardError("timeout", str(exc)) from exc
    except Exception as exc:
        raise ForwardError("unreachable", str(exc)) from exc

    elapsed_ms = int((time.monotonic() - started) * 1000)
    if resp.status_code >= 400:
        detail = ""
        try:
            detail = str(resp.json().get("detail") or "")
        except Exception:
            detail = resp.text[:200]
        raise ForwardError(f"upstream_{resp.status_code}", detail)

    try:
        body = resp.json()
    except Exception as exc:
        raise ForwardError("bad_response", str(exc)) from exc
    if not body.get("ok"):
        raise ForwardError("upstream_failed", str(body.get("error") or ""))

    logger.info(
        "mcp_tool_forwarded",
        server_id=server_id,
        tool=tool or op,
        op=op,
        owner=owner_endpoint,
        latency_ms=elapsed_ms,
        request_id=request_id,
    )
    return body.get("result")


async def forward_list_tools(
    owner_endpoint: str,
    *,
    server_id: int,
    user_id: Optional[str] = None,
    request_id: Optional[str] = None,
    config: Optional[ForwardConfig] = None,
) -> Any:
    """转发"列工具"。任务执行前必然先列工具，不转发的话带转发也跑不通任务。"""
    return await forward_tool_call(
        owner_endpoint,
        server_id=server_id,
        user_id=user_id,
        request_id=request_id,
        op="list",
        config=config,
    )