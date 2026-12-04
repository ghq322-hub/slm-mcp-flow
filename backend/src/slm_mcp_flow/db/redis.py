"""共享异步 Redis 客户端：任务快照、OIDC state、登录会话、配额限流统一复用。"""
import redis.asyncio as aioredis

from slm_mcp_flow.config import settings

redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

# 统一前缀命名空间
PREFIX_SNAPSHOT = "slm_mcp_flow:task_snapshot:"
PREFIX_OIDC_STATE = "slm_mcp_flow:oidc:state:"
PREFIX_SESSION = "slm_mcp_flow:session:"
PREFIX_QUOTA = "slm_mcp_flow:quota:"
PREFIX_RATE = "slm_mcp_flow:rate:"
PREFIX_ALERT_FAIL = "slm_mcp_flow:alert:fail:"
PREFIX_ALERT_ACTIVE = "slm_mcp_flow:alert:active:"
