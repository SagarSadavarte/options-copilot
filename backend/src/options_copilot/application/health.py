"""Readiness check use case (REQ-017, REQ-019, design.md §5.3 & §9, T-021)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from options_copilot.core.config.gate import AppEnv, MarketGate
from options_copilot.core.ports.cache import CachePort
from options_copilot.core.ports.clock import Clock
from options_copilot.core.ports.persistence import (
    MarketDataRepository,
    PartitionMaintainer,
    UnitOfWork,
)


@dataclass(frozen=True, slots=True)
class ReadinessResult:
    """Boolean readiness breakdown (never includes stack traces or connection details)."""

    ready: bool
    database: bool
    redis: bool
    market_profiles: bool
    partitions: bool
    live_markets: bool


class ReadinessCheckUseCase[TUow: UnitOfWork]:
    """Evaluates DB, Redis, market profiles, future partitions, and live-market gates."""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], TUow],
        market_data_repo_factory: Callable[[TUow], MarketDataRepository],
        partition_maintainer_factory: Callable[[TUow], PartitionMaintainer],
        cache: CachePort,
        gate: MarketGate,
        clock: Clock,
        profiles_loaded: bool = True,
        min_future_partitions: int = 2,
        on_check_error: Callable[[str, Exception], None] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._market_data_repo_factory = market_data_repo_factory
        self._partition_maintainer_factory = partition_maintainer_factory
        self._cache = cache
        self._gate = gate
        self._clock = clock
        self._profiles_loaded = profiles_loaded
        self._min_future_partitions = min_future_partitions
        self._on_check_error = on_check_error

    def _report_error(self, dependency: str, exc: Exception) -> None:
        if self._on_check_error is None:
            return
        try:
            self._on_check_error(dependency, exc)
        except Exception:
            return

    async def execute(self) -> ReadinessResult:
        database_ok = await self._check_database()
        redis_ok = await self._check_redis()
        market_profiles_ok = bool(self._profiles_loaded)
        partitions_ok = await self._check_partitions() if database_ok else False
        live_markets_ok = (
            len(self._gate.list_visible()) >= 1 if self._gate.app_env is AppEnv.PROD else True
        )
        ready = all((database_ok, redis_ok, market_profiles_ok, partitions_ok, live_markets_ok))
        return ReadinessResult(
            ready=ready,
            database=database_ok,
            redis=redis_ok,
            market_profiles=market_profiles_ok,
            partitions=partitions_ok,
            live_markets=live_markets_ok,
        )

    async def _check_database(self) -> bool:
        try:
            async with self._uow_factory() as uow:
                repo = self._market_data_repo_factory(uow)
                return bool(await repo.ping())
        except Exception as exc:
            self._report_error("database", exc)
            return False

    async def _check_redis(self) -> bool:
        try:
            return bool(await self._cache.ping())
        except Exception as exc:
            self._report_error("redis", exc)
            return False

    async def _check_partitions(self) -> bool:
        try:
            today = self._clock.today_utc()
            async with self._uow_factory() as uow:
                maintainer = self._partition_maintainer_factory(uow)
                chain_count = await maintainer.count_future_partitions(
                    "shared", "chain_snapshots", today
                )
                audit_count = await maintainer.count_future_partitions("system", "audit_log", today)
                return (
                    chain_count >= self._min_future_partitions
                    and audit_count >= self._min_future_partitions
                )
        except Exception as exc:
            self._report_error("partitions", exc)
            return False
