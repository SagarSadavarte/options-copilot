"""Unit tests verifying core Protocol port interfaces (REQ-008, AC-007)."""

from __future__ import annotations

import inspect
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Protocol, get_type_hints
from uuid import UUID

import pytest

from options_copilot.core.canonical.models import (
    AuditEntry,
    ChainSnapshot,
    ClaimedOutboxEvent,
    CorporateAction,
    CorporateEvent,
    Dividend,
    OptionContract,
    OutboxEvent,
    RiskFreeRatePoint,
    Underlying,
    UnderlyingBar,
)
from options_copilot.core.ports.cache import CachePort, RateLimiterPort
from options_copilot.core.ports.clock import Clock
from options_copilot.core.ports.market_data import MarketDataAdapter
from options_copilot.core.ports.messaging import EventPublisher
from options_copilot.core.ports.persistence import (
    AuditLogRepository,
    DedupeRepository,
    MarketDataRepository,
    OutboxRepository,
    PartitionMaintainer,
    UnitOfWork,
)

ALL_PORTS: tuple[type[object], ...] = (
    Clock,
    CachePort,
    RateLimiterPort,
    MarketDataAdapter,
    MarketDataRepository,
    OutboxRepository,
    AuditLogRepository,
    DedupeRepository,
    PartitionMaintainer,
    UnitOfWork,
    EventPublisher,
)

ASYNC_IO_METHODS: list[tuple[type[object], str]] = [
    (CachePort, "get"),
    (CachePort, "set"),
    (CachePort, "delete"),
    (CachePort, "ping"),
    (RateLimiterPort, "allow"),
    (MarketDataAdapter, "resolve_underlying"),
    (MarketDataAdapter, "get_latest_chain"),
    (MarketDataAdapter, "get_history"),
    (MarketDataAdapter, "get_underlying_history"),
    (MarketDataAdapter, "get_calendar"),
    (MarketDataAdapter, "get_risk_free_curve"),
    (MarketDataAdapter, "get_corporate_events"),
    (MarketDataAdapter, "get_corporate_actions"),
    (MarketDataAdapter, "get_dividends"),
    (MarketDataRepository, "insert_underlying"),
    (MarketDataRepository, "get_underlying_as_of"),
    (MarketDataRepository, "insert_contract"),
    (MarketDataRepository, "get_contract_as_of"),
    (MarketDataRepository, "append_chain_snapshots"),
    (MarketDataRepository, "get_chain_snapshots_as_of"),
    (MarketDataRepository, "get_corporate_events_as_of"),
    (MarketDataRepository, "get_dividends_as_of"),
    (MarketDataRepository, "append_corporate_actions"),
    (MarketDataRepository, "get_corporate_actions_as_of"),
    (MarketDataRepository, "append_risk_free_curve"),
    (MarketDataRepository, "get_risk_free_curve_as_of"),
    (MarketDataRepository, "ping"),
    (OutboxRepository, "add"),
    (OutboxRepository, "claim_pending"),
    (OutboxRepository, "mark_published"),
    (OutboxRepository, "mark_retry"),
    (OutboxRepository, "mark_dead_letter"),
    (AuditLogRepository, "append"),
    (DedupeRepository, "try_record_processed"),
    (PartitionMaintainer, "ensure_future_partitions"),
    (PartitionMaintainer, "ensure_partition_range"),
    (PartitionMaintainer, "count_future_partitions"),
    (UnitOfWork, "__aenter__"),
    (UnitOfWork, "__aexit__"),
    (UnitOfWork, "commit"),
    (UnitOfWork, "rollback"),
    (EventPublisher, "publish"),
]

HISTORICAL_UNDERLYING_METHODS = (
    "get_history",
    "get_underlying_history",
    "get_corporate_events",
    "get_corporate_actions",
    "get_dividends",
)

HISTORICAL_MARKET_DATA_METHODS = (
    "resolve_underlying",
    *HISTORICAL_UNDERLYING_METHODS,
    "get_calendar",
    "get_risk_free_curve",
)


@pytest.mark.parametrize("port", ALL_PORTS)
def test_every_port_is_a_typing_protocol(port: type[object]) -> None:
    assert issubclass(port, Protocol)  # type: ignore[arg-type]


@pytest.mark.parametrize(("port", "method_name"), ASYNC_IO_METHODS)
def test_all_io_port_methods_are_async(port: type[object], method_name: str) -> None:
    method = getattr(port, method_name)
    assert inspect.iscoroutinefunction(method), f"{port.__name__}.{method_name} must be async"


def test_clock_methods_are_synchronous() -> None:
    assert not inspect.iscoroutinefunction(Clock.now_utc)
    assert not inspect.iscoroutinefunction(Clock.today_utc)


def test_market_data_adapter_cutoff_contract() -> None:
    assert not hasattr(MarketDataAdapter, "get_chain")
    latest_sig = inspect.signature(MarketDataAdapter.get_latest_chain)
    assert "cutoff" not in latest_sig.parameters
    assert "underlying_ticker" in latest_sig.parameters
    for name in HISTORICAL_MARKET_DATA_METHODS:
        method = getattr(MarketDataAdapter, name)
        sig = inspect.signature(method)
        assert "cutoff" in sig.parameters, f"{name} must accept cutoff: datetime"
        hints = get_type_hints(method)
        assert hints["cutoff"] is datetime
    for name in HISTORICAL_UNDERLYING_METHODS:
        method = getattr(MarketDataAdapter, name)
        sig = inspect.signature(method)
        assert "underlying_id" in sig.parameters, f"{name} must accept underlying_id: UUID"
        assert "underlying_ticker" not in sig.parameters
        hints = get_type_hints(method)
        assert hints["underlying_id"] is UUID


class _FakeClock:
    def now_utc(self) -> datetime:
        return datetime(2026, 1, 15, 12, 0, tzinfo=UTC)

    def today_utc(self) -> date:
        return date(2026, 1, 15)


class _FakeCache:
    async def get(self, key: str) -> bytes | None:
        return None

    async def set(self, key: str, value: bytes, ttl_seconds: int) -> None:
        return None

    async def delete(self, key: str) -> None:
        return None

    async def ping(self) -> bool:
        return True


class _FakeRateLimiter:
    async def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        return True


class _FakeMarketDataAdapter:
    @property
    def market_code(self) -> str:
        return "xx"

    async def resolve_underlying(
        self, market_code: str, ticker: str, as_of_date: date, cutoff: datetime
    ) -> Underlying:
        raise NotImplementedError

    async def get_latest_chain(self, underlying_ticker: str) -> Sequence[ChainSnapshot]:
        return ()

    async def get_history(
        self, underlying_id: UUID, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]:
        return ()

    async def get_underlying_history(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[UnderlyingBar]:
        return ()

    async def get_calendar(
        self, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[date]:
        return ()

    async def get_risk_free_curve(
        self, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]:
        return ()

    async def get_corporate_events(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]:
        return ()

    async def get_corporate_actions(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]:
        return ()

    async def get_dividends(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]:
        return ()


class _FakeMarketDataRepo:
    async def insert_underlying(self, underlying: Underlying) -> None:
        return None

    async def get_underlying_as_of(
        self, underlying_id: UUID, cutoff: datetime
    ) -> Underlying | None:
        return None

    async def insert_contract(self, contract: OptionContract) -> None:
        return None

    async def get_contract_as_of(self, contract_id: str, cutoff: datetime) -> OptionContract | None:
        return None

    async def append_chain_snapshots(self, snapshots: Sequence[ChainSnapshot]) -> None:
        return None

    async def get_chain_snapshots_as_of(
        self, market_code: str, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]:
        return ()

    async def get_corporate_events_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]:
        return ()

    async def get_dividends_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]:
        return ()

    async def append_corporate_actions(self, actions: Sequence[CorporateAction]) -> None:
        return None

    async def get_corporate_actions_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]:
        return ()

    async def append_risk_free_curve(self, points: Sequence[RiskFreeRatePoint]) -> None:
        return None

    async def get_risk_free_curve_as_of(
        self, market_code: str, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]:
        return ()

    async def ping(self) -> bool:
        return True


class _FakeOutboxRepo:
    async def add(self, event: OutboxEvent) -> UUID:
        return event.event_id

    async def claim_pending(
        self,
        now_utc: datetime,
        batch_size: int,
        *,
        worker_id: str,
        lease_duration: timedelta,
    ) -> Sequence[ClaimedOutboxEvent]:
        return ()

    async def mark_published(
        self, event_id: UUID, published_at_utc: datetime, *, lease_token: UUID
    ) -> bool:
        return True

    async def mark_retry(
        self,
        event_id: UUID,
        attempts: int,
        next_attempt_at_utc: datetime,
        last_error: str,
        *,
        lease_token: UUID,
    ) -> bool:
        return True

    async def mark_dead_letter(
        self, event_id: UUID, attempts: int, last_error: str, *, lease_token: UUID
    ) -> bool:
        return True


class _FakeAuditRepo:
    async def append(self, entry: AuditEntry) -> UUID:
        return entry.audit_id


class _FakeDedupeRepo:
    async def try_record_processed(
        self, event_id: UUID, consumer_name: str, processed_at_utc: datetime
    ) -> bool:
        return True


class _FakePartitionMaintainer:
    async def ensure_future_partitions(self, ref_date: date, months_ahead: int = 3) -> list[str]:
        return []

    async def ensure_partition_range(self, start_date: date, end_date: date) -> list[str]:
        return []

    async def count_future_partitions(
        self, table_schema: str, table_name: str, ref_date: date
    ) -> int:
        return 3


class _FakeUnitOfWork:
    async def __aenter__(self) -> _FakeUnitOfWork:
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


class _FakePublisher:
    async def publish(self, event: OutboxEvent) -> None:
        return None


async def test_minimal_fakes_conform_to_protocols() -> None:
    clock: Clock = _FakeClock()
    cache: CachePort = _FakeCache()
    limiter: RateLimiterPort = _FakeRateLimiter()
    adapter: MarketDataAdapter = _FakeMarketDataAdapter()
    md_repo: MarketDataRepository = _FakeMarketDataRepo()
    outbox: OutboxRepository = _FakeOutboxRepo()
    audit: AuditLogRepository = _FakeAuditRepo()
    dedupe: DedupeRepository = _FakeDedupeRepo()
    parts: PartitionMaintainer = _FakePartitionMaintainer()
    uow: UnitOfWork = _FakeUnitOfWork()
    pub: EventPublisher = _FakePublisher()

    assert clock.today_utc() == date(2026, 1, 15)
    assert await cache.ping() is True
    assert await limiter.allow("k", 1, 60) is True
    assert adapter.market_code == "xx"
    assert await md_repo.ping() is True
    assert outbox is not None and audit is not None and dedupe is not None and pub is not None
    assert await parts.count_future_partitions("shared", "chain_snapshots", clock.today_utc()) == 3
    async with uow:
        await uow.commit()
