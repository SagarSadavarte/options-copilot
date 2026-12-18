"""Integration tests for RedisCache and RedisRateLimiter against Redis 7 (AC-013, T-018)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from redis.asyncio import Redis

from options_copilot.adapters.cache.redis_adapter import RedisCache, RedisRateLimiter

START = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC)


class _MutableClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now_utc(self) -> datetime:
        return self.current

    def today_utc(self) -> date:
        return self.current.date()


def test_redis_cache_get_set_pttl_delete_ping_and_prefix(redis_url: str) -> None:
    """AC-013: set/get/PTTL/delete/ping and optional key-prefix isolation against Redis 7."""
    key = f"cache-{uuid4().hex}"

    async def _run() -> None:
        client = Redis.from_url(redis_url)
        try:
            cache = RedisCache(client)
            assert await cache.ping() is True
            assert await cache.get(key) is None

            await cache.set(key, b"val", ttl_seconds=30)
            assert await cache.get(key) == b"val"

            pttl_ms = await client.pttl(key)
            assert 0 < pttl_ms <= 30_000

            # Optional key-prefix isolation.
            cache_a = RedisCache(client, key_prefix=f"t-a-{uuid4().hex[:6]}")
            cache_b = RedisCache(client, key_prefix=f"t-b-{uuid4().hex[:6]}")
            await cache_a.set("shared-key", b"a-val", ttl_seconds=30)
            assert await cache_a.get("shared-key") == b"a-val"
            assert await cache_b.get("shared-key") is None
            await cache_a.delete("shared-key")

            await cache.delete(key)
            assert await cache.get(key) is None
        finally:
            await client.aclose()

    asyncio.run(_run())


def test_redis_rate_limiter_atomic_window_and_concurrency(redis_url: str) -> None:
    """AC-013: Fixed-window rate limiter enforces limit atomically under concurrency."""
    key = f"rl-seq-{uuid4().hex}"
    race_key = f"rl-race-{uuid4().hex}"
    clock = _MutableClock(START)

    async def _run() -> None:
        client = Redis.from_url(redis_url)
        try:
            limiter = RedisRateLimiter(client, clock, key_prefix="ns1")
            other_ns = RedisRateLimiter(client, clock, key_prefix="ns2")

            assert await limiter.allow(key, limit=2, window_seconds=60) is True
            assert await limiter.allow(key, limit=2, window_seconds=60) is True
            assert await limiter.allow(key, limit=2, window_seconds=60) is False
            # Isolated namespace is unaffected.
            assert await other_ns.allow(key, limit=2, window_seconds=60) is True

            # Advancing injected clock resets window without waiting.
            clock.current = START + timedelta(seconds=60)
            assert await limiter.allow(key, limit=2, window_seconds=60) is True

            # Concurrent requests against the same key and window allow strictly `limit`.
            results = await asyncio.gather(
                *(limiter.allow(race_key, limit=2, window_seconds=60) for _ in range(10))
            )
            assert results.count(True) == 2
            assert results.count(False) == 8
        finally:
            await client.aclose()

    asyncio.run(_run())
