# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import asyncio
from typing import Any, Dict, Optional

from mcp.client.session import ClientSession
from mcp.client.sse import sse_client
from mcp.client.stdio import StdioServerParameters, stdio_client

from slm_mcp_flow.config import settings
from slm_mcp_flow.utils.logger import logger


class McpConnection:
    """单个 MCP Server 的连接封装，负责生命周期与资源释放。

    - local 模式：stdio 子进程在本实例内拉起（stdio_client）。
    - sidecar 模式：stdio 进程托管在独立 sidecar，后端不拉起本地子进程，
      而是连接 sidecar 经 HTTP/SSE 桥接暴露的远程端点（sse_client）。
    """

    def __init__(
        self,
        server_id: int,
        transport_type: str,
        config: dict,
        sidecar_handle: Optional[Dict[str, Any]] = None,
    ):
        self.server_id = server_id
        self.transport_type = transport_type
        self.config = config
        self.sidecar_handle = sidecar_handle or {}
        self.session: Optional[ClientSession] = None
        self._read_stream = None
        self._write_stream = None
        self._context_stack = None
        self._closed = False

    def _sidecar_endpoint(self) -> Optional[str]:
        """sidecar 模式下远程桥接端点；无则回退本地 stdio。"""
        if settings.MCP_STDIO_MODE != "sidecar":
            return None
        endpoint = (self.sidecar_handle or {}).get("endpoint")
        return endpoint or None

    async def start(self) -> None:
        if self.transport_type == "stdio":
            endpoint = self._sidecar_endpoint()
            if endpoint:
                # 远程 sidecar：经 SSE 连接独立托管的 stdio 进程
                self._context_stack = sse_client(endpoint)
                self._read_stream, self._write_stream = await self._context_stack.__aenter__()
            else:
                command = self.config.get("command")
                if not command:
                    raise ValueError("stdio transport requires 'command' or sidecar endpoint")
                env = self.config.get("env") or {}
                args = self.config.get("args") or []
                # stdio_client 接受命令列表；command 既可是 str 也可是 list
                cmd = command if isinstance(command, list) else [command] + args
                params = StdioServerParameters(command=cmd[0], args=cmd[1:], env=env or None)
                self._context_stack = stdio_client(params)
                self._read_stream, self._write_stream = await self._context_stack.__aenter__()
        elif self.transport_type == "sse":
            url = self.config.get("url")
            if not url:
                raise ValueError("sse transport requires 'url'")
            self._context_stack = sse_client(url)
            self._read_stream, self._write_stream = await self._context_stack.__aenter__()
        else:
            raise ValueError(f"unknown transport: {self.transport_type}")

        self.session = ClientSession(self._read_stream, self._write_stream)
        # mcp 2.x：需进入会话上下文以启动 dispatcher 任务，再做 initialize。
        await self.session.__aenter__()
        await asyncio.wait_for(self.session.initialize(), timeout=settings.MCP_CALL_TIMEOUT)
        logger.info("mcp_server_started", server_id=self.server_id, transport=self.transport_type)

    async def close(self) -> None:
        self._closed = True
        try:
            if self.session is not None:
                await self.session.__aexit__(None, None, None)
        except Exception as e:
            logger.warning("session_close_error", server_id=self.server_id, error=str(e))
        try:
            if self._context_stack is not None:
                await self._context_stack.__aexit__(None, None, None)
        except Exception as e:
            logger.warning("context_close_error", server_id=self.server_id, error=str(e))
        self.session = None
        logger.info("mcp_server_closed", server_id=self.server_id)

    async def ping(self) -> bool:
        """向 MCP 服务发 ping 探测活性；异常判为不可用。"""
        if self.session is None:
            return False
        await asyncio.wait_for(self.session.send_ping(), timeout=5)
        return True

    @property
    def alive(self) -> bool:
        return not self._closed and self.session is not None
