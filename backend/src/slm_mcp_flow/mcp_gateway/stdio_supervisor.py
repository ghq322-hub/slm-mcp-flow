# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""stdio MCP 进程监管抽象。

背景：stdio 类型 MCP 子进程默认跑在后端实例内，属于实例本地状态，多副本部署时
同一服务需要粘性会话，或把进程外置为独立 sidecar。本模块把“拉起/停止子进程”抽象出来，
便于在不改动连接层业务代码的前提下切换实现。

- LocalProcessSupervisor：进程内子进程模式（默认），生命周期仍由 McpConnection 管理。
- RemoteSidecarSupervisor：外置 sidecar 模式，通过 HTTP 调用独立进程管理服务拉起/回收子进程。

sidecar 服务约定接口（由独立部署的 sidecar 实现）：
- `POST {base}/servers`   body: `{server_id, command, args, env}`  -> `{sidecar_id, endpoint?}`
- `DELETE {base}/servers/{sidecar_id}`
- `GET  {base}/servers/{sidecar_id}` 健康状态（可选）
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import httpx

from slm_mcp_flow.config import settings


class StdioSupervisor(ABC):
    @abstractmethod
    async def start(self, server_id: int, config: Dict[str, Any]) -> Any:
        """拉起 stdio 进程，返回句柄。"""

    @abstractmethod
    async def stop(self, handle: Any) -> None:
        """停止/释放句柄对应的进程。"""

    async def health(self, handle: Any) -> bool:
        """探测托管进程是否存活；本地模式默认视为存活。"""
        return True


class LocalProcessSupervisor(StdioSupervisor):
    """进程内子进程模式：实际 stdio 生命周期由 McpConnection 管理，此处仅作占位。"""

    async def start(self, server_id: int, config: Dict[str, Any]) -> Dict[str, Any]:
        return {"mode": "local", "server_id": server_id}

    async def stop(self, handle: Any) -> None:
        return None


class RemoteSidecarSupervisor(StdioSupervisor):
    """外置 sidecar：通过 HTTP 把 stdio 进程托管到独立服务。"""

    def __init__(self, base_url: Optional[str] = None, timeout: float = 10.0) -> None:
        self.base_url = (base_url or settings.MCP_SIDECAR_URL).rstrip("/")
        self.timeout = timeout

    async def start(self, server_id: int, config: Dict[str, Any]) -> Dict[str, Any]:
        if not self.base_url:
            raise RuntimeError("MCP_SIDECAR_URL is not configured")
        payload = {
            "server_id": server_id,
            "command": config.get("command"),
            "args": config.get("args") or [],
            "env": config.get("env") or {},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.base_url}/servers", json=payload)
            resp.raise_for_status()
            body = resp.json() if resp.content else {}
        return {"mode": "sidecar", "sidecar_id": str(body.get("sidecar_id") or server_id), "endpoint": body.get("endpoint")}

    async def stop(self, handle: Any) -> None:
        if not self.base_url or not isinstance(handle, dict):
            return
        sidecar_id = handle.get("sidecar_id")
        if not sidecar_id:
            return
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            await client.delete(f"{self.base_url}/servers/{sidecar_id}")

    async def health(self, handle: Any) -> bool:
        if not self.base_url or not isinstance(handle, dict):
            return True
        sidecar_id = handle.get("sidecar_id")
        if not sidecar_id:
            return True
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(f"{self.base_url}/servers/{sidecar_id}")
            return resp.status_code < 500
        except Exception:
            return False


def get_supervisor(mode: Optional[str] = None) -> StdioSupervisor:
    mode = (mode or settings.MCP_STDIO_MODE).lower()
    if mode == "sidecar":
        return RemoteSidecarSupervisor()
    return LocalProcessSupervisor()
