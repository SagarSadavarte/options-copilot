"""Unit tests for ListMarketsUseCase, GetMarketUseCase, and ReadinessCheckUseCase (T-021)."""

from __future__ import annotations

import asyncio
import dataclasses
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from options_copilot.application.health import ReadinessCheckUseCase, ReadinessResult
from options_copilot.application.markets import GetMarketUseCase, ListMarketsUseCase
from options_copilot.core.config.gate import AppEnv, MarketGate
from options_copilot.core.config.loader import MarketProfileLoader
from options_copilot.core.config.market_profile import MarketProfile, MarketProfileRegistry
from options_copilot.core.errors import MarketUnavailableError

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"
TODAY = date(2026, 6, 15)


class _FixedClock:
    def __init__(self, today: date) -> None:
        self._today = today

    def now_utc(self) -> datetime:
        return datetime(self._today.year, self._today.month, self._today.day, 12, 0, tzinfo=UTC)

    def today_utc(self) -> date:
        return self._today


class _FakeUow:
    async def __aenter__(self) -> _FakeUow:
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


class _FakeMarketDataRepo:
    def __init__(self, *, ping_result: bool = True, ping_exc: Exception | None = None) -> None:
        self._ping_result = ping_result
        self._ping_exc = ping_exc

    async def ping(self) -> bool:
        if self._ping_exc is not None:
            raise self._ping_exc
        return self._ping_result


class _FakePartitionMaintainer:
    def __init__(
        self,
        *,
        chain_count: int = 2,
        audit_count: int = 2,
        exc: Exception | None = None,
    ) -> None:
        self._chain_count = chain_count
        self._audit_count = audit_count
        self._exc = exc

    async def ensure_future_partitions(self, ref_date: date, months_ahead: int = 3) -> list[str]:
        return []

    async def ensure_partition_range(self, start_date: date, end_date: date) -> list[str]:
        return []

    async def count_future_partitions(
        self, table_schema: str, table_name: str, ref_date: date
    ) -> int:
        if self._exc is not None:
            raise self._exc
        if (table_schema, table_name) == ("shared", "chain_snapshots"):
            return self._chain_count
        if (table_schema, table_name) == ("system", "audit_log"):
            return self._audit_count
        return 0


class _FakeCache:
    def __init__(self, *, ping_result: bool = True, ping_exc: Exception | None = None) -> None:
        self._ping_result = ping_result
        self._ping_exc = ping_exc

    async def get(self, key: str) -> bytes | None:
        return None

    async def set(self, key: str, value: bytes, ttl_seconds: int) -> None:
        return None

    async def delete(self, key: str) -> None:
        return None

    async def ping(self) -> bool:
        if self._ping_exc is not None:
            raise self._ping_exc
        return self._ping_result


def _load_real_us() -> MarketProfile:
    registry = MarketProfileLoader.load_all(REAL_MARKETS_DIR)
    profile = registry.get("us")
    assert profile is not None
    return profile


def _make_gate(profiles: list[MarketProfile], *, app_env: AppEnv = AppEnv.DEV) -> MarketGate:
    registry = MarketProfileRegistry({p.market_code: p for p in profiles})
    return MarketGate(registry, app_env=app_env, clock=_FixedClock(TODAY))


def test_list_and_get_markets_delegate_to_gate_with_anti_enumeration() -> None:
    base = _load_real_us()
    not_live = dataclasses.replace(base, enabled=True, go_live=False, effective_date=TODAY)
    disabled = dataclasses.replace(
        base, market_code="ca", enabled=False, go_live=False, effective_date=TODAY
    )

    dev_gate = _make_gate([not_live, disabled], app_env=AppEnv.DEV)
    prod_gate = _make_gate([not_live, disabled], app_env=AppEnv.PROD)

    async def _run() -> None:
        assert [p.market_code for p in await ListMarketsUseCase(dev_gate).execute()] == ["us"]
        assert (await GetMarketUseCase(dev_gate).execute("us")).market_code == "us"

        assert await ListMarketsUseCase(prod_gate).execute() == ()

        get_prod = GetMarketUseCase(prod_gate)
        with pytest.raises(MarketUnavailableError) as e_unknown:
            await get_prod.execute("zz")
        with pytest.raises(MarketUnavailableError) as e_disabled:
            await get_prod.execute("ca")
        with pytest.raises(MarketUnavailableError) as e_not_live:
            await get_prod.execute("us")

        assert type(e_unknown.value) is type(e_disabled.value) is type(e_not_live.value)
        assert str(e_unknown.value) == str(e_disabled.value) == str(e_not_live.value)
        assert e_unknown.value.args == e_disabled.value.args == e_not_live.value.args

    asyncio.run(_run())


def _build_readiness(
    *,
    app_env: AppEnv = AppEnv.PROD,
    profiles: list[MarketProfile] | None = None,
    db_ping: bool = True,
    db_exc: Exception | None = None,
    redis_ping: bool = True,
    redis_exc: Exception | None = None,
    profiles_loaded: bool = True,
    chain_count: int = 2,
    audit_count: int = 2,
    part_exc: Exception | None = None,
) -> ReadinessCheckUseCase[_FakeUow]:
    if profiles is None:
        base = _load_real_us()
        profiles = [dataclasses.replace(base, enabled=True, go_live=True, effective_date=TODAY)]
    gate = _make_gate(profiles, app_env=app_env)
    return ReadinessCheckUseCase(
        uow_factory=_FakeUow,
        market_data_repo_factory=lambda _uow: _FakeMarketDataRepo(
            ping_result=db_ping, ping_exc=db_exc
        ),  # type: ignore[arg-type,return-value]
        partition_maintainer_factory=lambda _uow: _FakePartitionMaintainer(
            chain_count=chain_count, audit_count=audit_count, exc=part_exc
        ),
        cache=_FakeCache(ping_result=redis_ping, ping_exc=redis_exc),
        gate=gate,
        clock=_FixedClock(TODAY),
        profiles_loaded=profiles_loaded,
    )


def test_readiness_all_healthy_and_dev_zero_live_markets() -> None:
    async def _run() -> None:
        res = await _build_readiness(app_env=AppEnv.PROD).execute()
        assert res == ReadinessResult(
            ready=True,
            database=True,
            redis=True,
            market_profiles=True,
            partitions=True,
            live_markets=True,
        )

        # Dev allows zero live markets.
        dev_res = await _build_readiness(app_env=AppEnv.DEV, profiles=[]).execute()
        assert dev_res.ready is True
        assert dev_res.live_markets is True

    asyncio.run(_run())


def test_readiness_individual_failures_and_exception_safety() -> None:
    async def _run() -> None:
        # 1. DB ping False / raises
        r_db_false = await _build_readiness(db_ping=False).execute()
        assert r_db_false.ready is False and r_db_false.database is False

        r_db_exc = await _build_readiness(db_exc=RuntimeError("password=leak@db:5432")).execute()
        assert r_db_exc.ready is False and r_db_exc.database is False

        # 2. Redis ping False / raises
        r_redis_false = await _build_readiness(redis_ping=False).execute()
        assert r_redis_false.ready is False and r_redis_false.redis is False

        r_redis_exc = await _build_readiness(redis_exc=ConnectionError("redis down")).execute()
        assert r_redis_exc.ready is False and r_redis_exc.redis is False

        # 3. Market profiles unloaded
        r_prof = await _build_readiness(profiles_loaded=False).execute()
        assert r_prof.ready is False and r_prof.market_profiles is False

        # 4. chain_snapshots future partitions < 2
        r_chain = await _build_readiness(chain_count=1, audit_count=2).execute()
        assert r_chain.ready is False and r_chain.partitions is False

        # 5. audit_log future partitions < 2
        r_audit = await _build_readiness(chain_count=2, audit_count=1).execute()
        assert r_audit.ready is False and r_audit.partitions is False

        r_part_exc = await _build_readiness(part_exc=RuntimeError("query error")).execute()
        assert r_part_exc.ready is False and r_part_exc.partitions is False

        # 6. prod with zero live markets
        r_live = await _build_readiness(app_env=AppEnv.PROD, profiles=[]).execute()
        assert r_live.ready is False and r_live.live_markets is False

    asyncio.run(_run())


def test_readiness_invokes_on_check_error_callback_for_each_dependency() -> None:
    seen: list[tuple[str, str]] = []

    def _on_err(dep: str, exc: Exception) -> None:
        seen.append((dep, type(exc).__name__))

    async def _run() -> None:
        base = _load_real_us()
        gate = _make_gate(
            [dataclasses.replace(base, enabled=True, go_live=True, effective_date=TODAY)],
            app_env=AppEnv.PROD,
        )
        uc = ReadinessCheckUseCase(
            uow_factory=_FakeUow,
            market_data_repo_factory=lambda _uow: _FakeMarketDataRepo(
                ping_exc=RuntimeError("db password=secret")
            ),  # type: ignore[arg-type,return-value]
            partition_maintainer_factory=lambda _uow: _FakePartitionMaintainer(),
            cache=_FakeCache(ping_exc=ConnectionError("redis password=secret")),
            gate=gate,
            clock=_FixedClock(TODAY),
            on_check_error=_on_err,
        )
        res = await uc.execute()
        assert res.ready is False
        assert res.database is False and res.redis is False
        assert ("database", "RuntimeError") in seen
        assert ("redis", "ConnectionError") in seen

        seen.clear()
        uc_part = ReadinessCheckUseCase(
            uow_factory=_FakeUow,
            market_data_repo_factory=lambda _uow: _FakeMarketDataRepo(),  # type: ignore[arg-type,return-value]
            partition_maintainer_factory=lambda _uow: _FakePartitionMaintainer(
                exc=TimeoutError("part timeout")
            ),
            cache=_FakeCache(),
            gate=gate,
            clock=_FixedClock(TODAY),
            on_check_error=_on_err,
        )
        res_part = await uc_part.execute()
        assert res_part.ready is False and res_part.partitions is False
        assert seen == [("partitions", "TimeoutError")]

    asyncio.run(_run())
