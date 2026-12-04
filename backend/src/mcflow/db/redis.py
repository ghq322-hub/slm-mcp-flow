"""共享异步 Redis 客户端：任务快照、OIDC state、登录会话、配额限流统一复用。"""
import redis.asyncio as aioredis

from mcflow.config import settings

redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

# 统一前缀命名空间
PREFIX_SNAPSHOT = "mcflow:task_snapshot:"
PREFIX_OIDC_STATE = "mcflow:oidc:state:"
PREFIX_SESSION = "mcflow:session:"
PREFIX_QUOTA = "mcflow:quota:"
PREFIX_RATE = "mcflow:rate:"
PREFIX_ALERT_FAIL = "mcflow:alert:fail:"
PREFIX_ALERT_ACTIVE = "mcflow:alert:active:"
