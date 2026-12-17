"""Cache and rate-limiter port interfaces."""

from __future__ import annotations

from typing import Protocol


class CachePort(Protocol):
    async def get(self, key: str) -> bytes | None: ...

    async def set(self, key: str, value: bytes, ttl_seconds: int) -> None: ...

    async def delete(self, key: str) -> None: ...

    async def ping(self) -> bool: ...


class RateLimiterPort(Protocol):
    async def allow(self, key: str, limit: int, window_seconds: int) -> bool: ...
