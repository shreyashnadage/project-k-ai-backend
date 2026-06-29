"""Redis connection pool."""

from __future__ import annotations

import redis.asyncio as aioredis

from agent.core.settings import Settings

_pool: aioredis.Redis | None = None


def get_redis(settings: Settings | None = None) -> aioredis.Redis:
    """Get or create the Redis client (singleton)."""
    global _pool
    if _pool is None:
        if settings is None:
            from agent.core.settings import get_settings
            settings = get_settings()
        _pool = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
        )
    return _pool


async def close_redis() -> None:
    """Close the Redis connection pool."""
    global _pool
    if _pool is not None:
        await _pool.aclose()
        _pool = None
