# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""共享异步 Redis 客户端：任务快照、OIDC state、登录会话、配额限流统一复用。"""
import redis.asyncio as aioredis

from slm_mcp_flow.config import settings

redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

# 统一前缀命名空间
PREFIX_SNAPSHOT = "slm_mcp_flow:task_snapshot:"
PREFIX_OIDC_STATE = "slm_mcp_flow:oidc:state:"
PREFIX_SESSION = "slm_mcp_flow:session:"
# 登录一次性兑换码：避免把会话 token 放进跳转 URL
PREFIX_EXCHANGE = "slm_mcp_flow:auth:exchange:"
PREFIX_QUOTA = "slm_mcp_flow:quota:"
PREFIX_RATE = "slm_mcp_flow:rate:"
PREFIX_ALERT_FAIL = "slm_mcp_flow:alert:fail:"
PREFIX_ALERT_ACTIVE = "slm_mcp_flow:alert:active:"
