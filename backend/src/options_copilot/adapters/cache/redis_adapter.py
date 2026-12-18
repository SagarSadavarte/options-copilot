"""Redis async cache and atomic fixed-window rate-limiter adapters (REQ-016, T-018)."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any, cast

from redis.asyncio import Redis

from options_copilot.core.ports.clock import Clock

_FIXED_WINDOW_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
end
return current
"""


def _prefixed_key(prefix: str, key: str) -> str:
    if not prefix:
        return key
    return f"{prefix}:{key}"


def _normalize_prefix(key_prefix: str) -> str:
    return key_prefix.rstrip(":")


class RedisCache:
    """Async Redis implementation of core.ports.cache.CachePort."""

    def __init__(self, client: Redis, *, key_prefix: str = "") -> None:
        self._client = client
        self._prefix = _normalize_prefix(key_prefix)

    async def get(self, key: str) -> bytes | None:
        value = await self._client.get(_prefixed_key(self._prefix, key))
        if value is None:
            return None
        if isinstance(value, bytes):
            return value
        return bytes(value)

    async def set(self, key: str, value: bytes, ttl_seconds: int) -> None:
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be a positive integer")
        await self._client.set(_prefixed_key(self._prefix, key), value, ex=ttl_seconds)

    async def delete(self, key: str) -> None:
        await self._client.delete(_prefixed_key(self._prefix, key))

    async def ping(self) -> bool:
        return bool(await cast(Awaitable[Any], self._client.ping()))


class RedisRateLimiter:
    """Atomic fixed-window Redis rate limiter keyed by injected Clock buckets."""

    def __init__(self, client: Redis, clock: Clock, *, key_prefix: str = "") -> None:
        self._client = client
        self._clock = clock
        self._prefix = _normalize_prefix(key_prefix)

    async def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("limit must be a non-negative integer")
        if (
            isinstance(window_seconds, bool)
            or not isinstance(window_seconds, int)
            or window_seconds <= 0
        ):
            raise ValueError("window_seconds must be a positive integer")
        if limit == 0:
            return False

        bucket = int(self._clock.now_utc().timestamp()) // window_seconds
        scoped = _prefixed_key(self._prefix, key)
        bucket_key = f"rl:{scoped}:{bucket}"
        count = int(
            await cast(
                Awaitable[Any],
                self._client.eval(_FIXED_WINDOW_LUA, 1, bucket_key, window_seconds),
            )
        )
        return count <= limit
