# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import asyncio
from typing import Any, Dict, Optional

from slm_mcp_flow.config import settings
from slm_mcp_flow.mcp_gateway.server_conn import McpConnection
from slm_mcp_flow.mcp_gateway.stdio_supervisor import get_supervisor
from slm_mcp_flow.utils.logger import logger


class McpManager:
    """进程内单例：管理所有已注册 MCP Server 连接，含周期健康检查与自动重启。"""

    def __init__(self) -> None:
        self.connections: Dict[int, McpConnection] = {}
        # 注册元数据：传输类型、配置、sidecar 句柄、重启次数、状态
        self._meta: Dict[int, Dict[str, Any]] = {}
        self._monitor_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def register_server(self, server_id: int, transport_type: str, config: dict) -> McpConnection:
        # 重复注册先释放旧连接，避免子进程泄漏
        await self.unregister_server(server_id)

        # stdio 进程监管：local 为占位，sidecar 模式告知远程独立服务拉起
        supervisor = get_supervisor()
        handle: Any = None
        if transport_type == "stdio":
            handle = await supervisor.start(server_id, config)

        conn = McpConnection(server_id, transport_type, config, sidecar_handle=handle)
        await conn.start()
        self.connections[server_id] = conn
        self._meta[server_id] = {
            "transport": transport_type,
            "config": config,
            "handle": handle,
            "restart_count": 0,
            "status": "running",
        }
        return conn

    def get_connection(self, server_id: int) -> Optional[McpConnection]:
        return self.connections.get(server_id)

    def local_server_ids(self) -> list:
        """本副本当前持有连接的 server id（商业版注册归属时用来上报）。"""
        return sorted(self.connections.keys())

    def has_local_connection(self, server_id: int) -> bool:
        conn = self.connections.get(server_id)
        return bool(conn and conn.alive)

    def get_status(self, server_id: int) -> Optional[Dict[str, Any]]:
        meta = self._meta.get(server_id)
        if not meta:
            return None
        return {"status": meta["status"], "restart_count": meta["restart_count"]}

    async def unregister_server(self, server_id: int) -> None:
        conn = self.connections.pop(server_id, None)
        if conn is not None:
            await conn.close()
        meta = self._meta.pop(server_id, None)
        if meta and meta.get("handle") is not None:
            supervisor = get_supervisor()
            try:
                await supervisor.stop(meta["handle"])
            except Exception as e:
                logger.warning("supervisor_stop_error", server_id=server_id, error=str(e))

    async def _restart(self, server_id: int) -> None:
        meta = self._meta.get(server_id)
        if not meta:
            return
        # 关闭旧连接并回收旧 sidecar 句柄
        old = self.connections.pop(server_id, None)
        if old is not None:
            await old.close()
        supervisor = get_supervisor()
        if meta.get("handle") is not None:
            try:
                await supervisor.stop(meta["handle"])
            except Exception as e:
                logger.warning("supervisor_stop_error", server_id=server_id, error=str(e))

        handle: Any = None
        if meta["transport"] == "stdio":
            handle = await supervisor.start(server_id, meta["config"])
        conn = McpConnection(server_id, meta["transport"], meta["config"], sidecar_handle=handle)
        await conn.start()
        self.connections[server_id] = conn
        meta["handle"] = handle
        meta["restart_count"] += 1
        meta["status"] = "running"

    async def _check_one(self, server_id: int) -> None:
        conn = self.connections.get(server_id)
        meta = self._meta.get(server_id)
        if conn is None or meta is None:
            return
        try:
            if not await conn.ping():
                raise RuntimeError("ping returned false")
        except Exception as e:
            logger.warning("health_check_failed", server_id=server_id, error=str(e))
            if meta["restart_count"] >= settings.HEALTH_CHECK_MAX_RESTART:
                meta["status"] = "error"
                dead = self.connections.pop(server_id, None)
                if dead is not None:
                    await dead.close()
                logger.error("mcp_server_dead", server_id=server_id, restarts=meta["restart_count"])
                return
            try:
                await self._restart(server_id)
                logger.info("mcp_server_restarted", server_id=server_id, restarts=meta["restart_count"])
            except Exception as re:
                logger.warning("restart_failed", server_id=server_id, error=str(re))

    async def _monitor_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                for sid in list(self.connections.keys()):
                    await self._check_one(sid)
            except Exception as e:
                logger.warning("monitor_loop_error", error=str(e))
            await asyncio.sleep(settings.HEALTH_CHECK_INTERVAL)

    def start_health_monitor(self) -> None:
        if not settings.HEALTH_CHECK_ENABLED or self._monitor_task is not None:
            return
        self._stop_event.clear()
        self._monitor_task = asyncio.create_task(self._monitor_loop())
        logger.info("mcp_health_monitor_started")

    async def stop_health_monitor(self) -> None:
        self._stop_event.set()
        if self._monitor_task is not None:
            await self._monitor_task
            self._monitor_task = None

    async def close_all(self) -> None:
        await self.stop_health_monitor()
        for server_id in list(self.connections.keys()):
            await self.unregister_server(server_id)
        logger.info("mcp_manager_closed")


mcp_manager = McpManager()
