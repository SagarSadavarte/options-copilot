"""Unit tests for RedisRateLimiter deterministic clock windowing (AC-013, T-018)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest

from options_copilot.adapters.cache.redis_adapter import RedisRateLimiter

START = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC)


class _MutableClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now_utc(self) -> datetime:
        return self.current

    def today_utc(self) -> date:
        return self.current.date()


class _FakeEvalRedis:
    """In-memory stub simulating the atomic INCR + EXPIRE Lua script."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    async def eval(self, script: str, numkeys: int, key: str, ttl: int) -> int:
        assert numkeys == 1
        assert "INCR" in script and "EXPIRE" in script
        current = self.counts.get(key, 0) + 1
        self.counts[key] = current
        if current == 1:
            self.ttls[key] = int(ttl)
        return current


def test_rate_limiter_window_and_reset_via_clock() -> None:
    """limit=2 allows True, True, False; advancing Clock by window_seconds resets."""
    clock = _MutableClock(START)
    redis_stub = _FakeEvalRedis()
    limiter = RedisRateLimiter(redis_stub, clock)  # type: ignore[arg-type]

    async def _run() -> None:
        assert await limiter.allow("user:1", limit=2, window_seconds=60) is True
        assert await limiter.allow("user:1", limit=2, window_seconds=60) is True
        assert await limiter.allow("user:1", limit=2, window_seconds=60) is False

        # Still inside the same 60-second bucket at +59s.
        clock.current = START + timedelta(seconds=59)
        assert await limiter.allow("user:1", limit=2, window_seconds=60) is False

        # Advancing to +60s enters the next bucket and resets the quota.
        clock.current = START + timedelta(seconds=60)
        assert await limiter.allow("user:1", limit=2, window_seconds=60) is True
        assert await limiter.allow("user:1", limit=2, window_seconds=60) is True
        assert await limiter.allow("user:1", limit=2, window_seconds=60) is False

        assert len(redis_stub.counts) == 2
        assert all(ttl == 60 for ttl in redis_stub.ttls.values())

    asyncio.run(_run())


def test_rate_limiter_key_prefix_isolation_and_validation() -> None:
    clock = _MutableClock(START)
    redis_stub = _FakeEvalRedis()
    limiter_a = RedisRateLimiter(redis_stub, clock, key_prefix="tenant-a")  # type: ignore[arg-type]
    limiter_b = RedisRateLimiter(redis_stub, clock, key_prefix="tenant-b:")  # type: ignore[arg-type]

    async def _run() -> None:
        assert await limiter_a.allow("k", limit=1, window_seconds=60) is True
        assert await limiter_a.allow("k", limit=1, window_seconds=60) is False
        assert await limiter_b.allow("k", limit=1, window_seconds=60) is True

        assert await limiter_a.allow("zero", limit=0, window_seconds=60) is False
        with pytest.raises(ValueError, match="limit"):
            await limiter_a.allow("k", limit=-1, window_seconds=60)
        with pytest.raises(ValueError, match="window_seconds"):
            await limiter_a.allow("k", limit=1, window_seconds=0)

    asyncio.run(_run())
