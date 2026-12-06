# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import asyncio
import time
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from slm_mcp_flow.agent_runtime.metrics import record_metric
from slm_mcp_flow.agent_runtime.plugins import (
    ToolValidator,
    ValidationContext,
    run_validators,
)
from slm_mcp_flow.config import settings
from slm_mcp_flow.db.models import AuditLog, McpServer
from slm_mcp_flow.mcp_gateway.forward import (
    ForwardError,
    forward_config,
    forward_list_tools,
    forward_tool_call,
)
from slm_mcp_flow.mcp_gateway.manager import mcp_manager
from slm_mcp_flow.mcp_gateway.routing import McpServerOnOtherReplica, resolve_route
from slm_mcp_flow.utils.logger import logger
from slm_mcp_flow.utils.security import mask_value, sanitize

# 转发未发生（未启用 / 失败）的哨兵：与"转发成功但结果是 None"区分开
_NOT_FORWARDED = object()


class _WhitelistValidator:
    """内置校验器：服务级工具白名单。"""

    name = "whitelist"

    def __init__(self, proxy: "ToolProxy"):
        self.proxy = proxy

    def validate(self, ctx: ValidationContext) -> None:
        self.proxy._check_whitelist(ctx.server_id, ctx.tool_name)


class _RbacValidator:
    """内置校验器：RBAC 角色工具授权。"""

    name = "rbac"

    def __init__(self, proxy: "ToolProxy"):
        self.proxy = proxy

    def validate(self, ctx: ValidationContext) -> None:
        self.proxy._check_rbac(ctx.server_id, ctx.tool_name, ctx.user_id)


class ToolProxy:
    """MCP 工具统一代理：列表拉取、白名单 + RBAC 校验、超时/重试/降级、审计落库（脱敏）。"""

    def __init__(self, db: Session, tenant_id: str = "default"):
        self.db = db
        self.tenant_id = tenant_id

    async def _require_connection(self, server_id: int):
        """拿本副本的连接；没有则问路由钩子归属，查得到就明确告知该去哪。"""
        conn = mcp_manager.get_connection(server_id)
        if conn and conn.alive:
            return conn
        decision = await resolve_route(server_id)
        if decision is not None and decision.known:
            raise McpServerOnOtherReplica(server_id, decision.owner_endpoint)
        raise RuntimeError("MCP server not connected")

    async def list_tools(self, server_id: int) -> List[Dict[str, Any]]:
        try:
            conn = await self._require_connection(server_id)
        except McpServerOnOtherReplica as exc:
            # 任务执行前必然先列工具：这里不转发，带转发也跑不通任务
            cfg = forward_config()
            if cfg.enabled:
                try:
                    return await forward_list_tools(exc.owner_endpoint, server_id=server_id, config=cfg)
                except ForwardError as err:
                    logger.warning("mcp_forward_list_failed", server_id=server_id,
                                   reason=err.reason, detail=err.detail)
            raise
        resp = await conn.session.list_tools()
        tools = []
        for tool in resp.tools:
            tools.append(
                {
                    "name": tool.name,
                    "description": tool.description or "",
                    "inputSchema": (
                        getattr(tool, "input_schema", None)
                        or getattr(tool, "inputSchema", None)
                        or {"type": "object", "properties": {}}
                    ),
                }
            )
        return tools

    # ---------- 权限校验 ----------

    def _check_whitelist(self, server_id: int, tool_name: str) -> None:
        server: Optional[McpServer] = (
            self.db.query(McpServer)
            .filter(McpServer.id == server_id, McpServer.tenant_id == self.tenant_id)
            .first()
        )
        if server is None:
            raise PermissionError(f"server {server_id} not found")
        allowed = server.allowed_tools
        if allowed is not None and tool_name not in allowed:
            raise PermissionError(f"tool '{tool_name}' is not in whitelist")

    def _check_rbac(self, server_id: int, tool_name: str, user_id: Optional[str]) -> None:
        from slm_mcp_flow.rbac import assert_tool_permitted

        assert_tool_permitted(self.db, self.tenant_id, server_id, tool_name, user_id)

    def _run_validators(
        self, server_id: int, tool_name: str, user_id: Optional[str], arguments: Dict[str, Any]
    ) -> None:
        ctx = ValidationContext(
            tenant_id=self.tenant_id,
            server_id=server_id,
            tool_name=tool_name,
            user_id=user_id,
            arguments=arguments,
            db=self.db,
        )
        run_validators([_WhitelistValidator(self), _RbacValidator(self)], ctx)

    # ---------- 审计 ----------

    def _write_audit(self, kind: str, server_id: int, tool_name: Optional[str], user_id: Optional[str],
                     status: str, payload: Any, error: Optional[str] = None) -> None:
        entry = AuditLog(
            tenant_id=self.tenant_id,
            kind=kind,
            server_id=server_id,
            tool_name=tool_name,
            user_id=user_id,
            status=status,
            payload=sanitize(payload),
            error=mask_value(error) if error else None,
        )
        self.db.add(entry)
        self.db.commit()

    # ---------- 调用 ----------

    @staticmethod
    def _is_retryable(exc: Exception) -> bool:
        # 权限/参数类错误不重试；连接、超时、瞬时故障可重试
        # "连接在别的副本"重试多少次都一样，只会把延迟放大，必须直接抛出
        if isinstance(exc, McpServerOnOtherReplica):
            return False
        return not isinstance(exc, PermissionError)

    async def _forward(
        self,
        exc: McpServerOnOtherReplica,
        server_id: int,
        tool_name: str,
        arguments: Dict[str, Any],
        user_id: Optional[str],
    ) -> Any:
        """尝试转发到持有连接的副本；未启用或失败都返回哨兵，让上层维持 409 语义。"""
        cfg = forward_config()
        if not cfg.enabled:
            return _NOT_FORWARDED
        try:
            return await forward_tool_call(
                exc.owner_endpoint,
                server_id=server_id,
                tool=tool_name,
                arguments=arguments,
                user_id=user_id,
                config=cfg,
            )
        except ForwardError as err:
            # 明确记下失败原因，但不改变对外行为：调用方仍看到 409 + 归属 endpoint
            logger.warning(
                "mcp_forward_failed",
                server_id=server_id,
                tool=tool_name,
                owner=exc.owner_endpoint,
                reason=err.reason,
                detail=err.detail,
            )
            return _NOT_FORWARDED

    async def _invoke_once(self, server_id: int, tool_name: str, arguments: Dict[str, Any],
                           user_id: Optional[str] = None) -> Any:
        try:
            conn = await self._require_connection(server_id)
        except McpServerOnOtherReplica as exc:
            # 连接在别的副本：开了转发就替调用方跑一趟，否则维持 409（调用方自己重试）
            forwarded = await self._forward(exc, server_id, tool_name, arguments, user_id)
            if forwarded is not _NOT_FORWARDED:
                return forwarded
            raise

        start = time.monotonic()
        try:
            result = await asyncio.wait_for(
                conn.session.call_tool(tool_name, arguments=arguments),
                timeout=settings.MCP_CALL_TIMEOUT,
            )
            latency_ms = int((time.monotonic() - start) * 1000)
            await record_metric(self.db, self.tenant_id, server_id, tool_name, latency_ms, "success")
            return result.model_dump() if hasattr(result, "model_dump") else result
        except asyncio.TimeoutError as e:
            latency_ms = int((time.monotonic() - start) * 1000)
            await record_metric(self.db, self.tenant_id, server_id, tool_name, latency_ms, "timeout", str(e))
            raise
        except PermissionError as e:
            latency_ms = int((time.monotonic() - start) * 1000)
            await record_metric(self.db, self.tenant_id, server_id, tool_name, latency_ms, "permission", str(e))
            raise
        except Exception as e:
            latency_ms = int((time.monotonic() - start) * 1000)
            await record_metric(self.db, self.tenant_id, server_id, tool_name, latency_ms, "error", str(e))
            raise

    async def call_tool(
        self,
        server_id: int,
        tool_name: str,
        arguments: Dict[str, Any],
        user_id: Optional[str] = None,
    ) -> Any:
        """单次调用（兼容旧接口）：权限校验 + 审计 + 超时，失败直接抛出。"""
        self._run_validators(server_id, tool_name, user_id, arguments)
        self._write_audit("mcp_tool_call", server_id, tool_name, user_id, "started",
                          {"arguments": arguments})
        try:
            result = await self._invoke_once(server_id, tool_name, arguments, user_id)
            self._write_audit("mcp_tool_call", server_id, tool_name, user_id, "success",
                              {"arguments": arguments, "result": result})
            logger.info("tool_call_success", server_id=server_id, tool=tool_name)
            return result
        except Exception as e:
            self._write_audit("mcp_tool_call", server_id, tool_name, user_id, "error",
                              {"arguments": arguments}, error=str(e))
            logger.warning("tool_call_error", server_id=server_id, tool=tool_name, error=str(e))
            raise

    async def call_tool_with_retry(
        self,
        server_id: int,
        tool_name: str,
        arguments: Dict[str, Any],
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        带重试与降级的调用，返回标准化结构：
        成功 -> {"ok": True, "result": ..., "attempts": n}
        降级 -> {"ok": False, "degraded": True, "error": ..., "attempts": n, "hint": ...}
        权限拒绝仍抛出 PermissionError（由上层转成降级消息）。
        """
        self._run_validators(server_id, tool_name, user_id, arguments)
        self._write_audit("mcp_tool_call", server_id, tool_name, user_id, "started",
                          {"arguments": arguments})

        last_exc: Optional[Exception] = None
        attempts = 0
        for attempt in range(settings.TOOL_MAX_RETRIES + 1):
            attempts = attempt + 1
            try:
                result = await self._invoke_once(server_id, tool_name, arguments, user_id)
                self._write_audit(
                    "mcp_tool_call", server_id, tool_name, user_id, "success",
                    {"arguments": arguments, "result": result, "attempts": attempts},
                )
                logger.info("tool_call_success", server_id=server_id, tool=tool_name, attempts=attempts)
                return {"ok": True, "result": result, "attempts": attempts}
            except Exception as e:
                last_exc = e
                if not self._is_retryable(e) or attempt >= settings.TOOL_MAX_RETRIES:
                    break
                await asyncio.sleep(settings.TOOL_RETRY_BACKOFF * (2 ** attempt))

        self._write_audit(
            "mcp_tool_call", server_id, tool_name, user_id, "degraded",
            {"arguments": arguments, "attempts": attempts}, error=str(last_exc),
        )
        logger.warning("tool_call_degraded", server_id=server_id, tool=tool_name, attempts=attempts,
                       error=str(last_exc))
        return {
            "ok": False,
            "degraded": True,
            "error": str(last_exc),
            "attempts": attempts,
            "hint": "工具暂不可用，请基于已有信息回答，或稍后重试该操作。",
        }
