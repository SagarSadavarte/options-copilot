"""Persistence repository and unit-of-work port interfaces (design.md §4)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Protocol
from uuid import UUID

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
)


class MarketDataRepository(Protocol):
    async def insert_underlying(self, underlying: Underlying) -> None: ...

    async def get_underlying_as_of(
        self, underlying_id: UUID, cutoff: datetime
    ) -> Underlying | None: ...

    async def insert_contract(self, contract: OptionContract) -> None: ...

    async def get_contract_as_of(
        self, contract_id: str, cutoff: datetime
    ) -> OptionContract | None: ...

    async def append_chain_snapshots(self, snapshots: Sequence[ChainSnapshot]) -> None: ...

    async def get_chain_snapshots_as_of(
        self, market_code: str, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]: ...

    async def get_corporate_events_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]: ...

    async def get_dividends_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]: ...

    async def append_corporate_actions(self, actions: Sequence[CorporateAction]) -> None: ...

    async def get_corporate_actions_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]: ...

    async def append_risk_free_curve(self, points: Sequence[RiskFreeRatePoint]) -> None: ...

    async def get_risk_free_curve_as_of(
        self, market_code: str, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]: ...

    async def ping(self) -> bool: ...


class OutboxRepository(Protocol):
    """INSERT-only for app_api/app_worker: uses client-generated event_id, NEVER SQL RETURNING."""

    async def add(self, event: OutboxEvent) -> UUID: ...

    async def claim_pending(
        self,
        now_utc: datetime,
        batch_size: int,
        *,
        worker_id: str,
        lease_duration: timedelta,
    ) -> Sequence[ClaimedOutboxEvent]: ...

    async def mark_published(
        self, event_id: UUID, published_at_utc: datetime, *, lease_token: UUID
    ) -> bool: ...

    async def mark_retry(
        self,
        event_id: UUID,
        attempts: int,
        next_attempt_at_utc: datetime,
        last_error: str,
        *,
        lease_token: UUID,
    ) -> bool: ...

    async def mark_dead_letter(
        self, event_id: UUID, attempts: int, last_error: str, *, lease_token: UUID
    ) -> bool: ...


class AuditLogRepository(Protocol):
    """INSERT-only for app_api/app_worker/app_relay: client-generated audit_id, NO RETURNING."""

    async def append(self, entry: AuditEntry) -> UUID: ...


class DedupeRepository(Protocol):
    async def try_record_processed(
        self, event_id: UUID, consumer_name: str, processed_at_utc: datetime
    ) -> bool:
        """Return True if newly recorded; False if already processed (idempotent duplicate)."""
        ...


class PartitionMaintainer(Protocol):
    async def ensure_future_partitions(
        self, ref_date: date, months_ahead: int = 3
    ) -> list[str]: ...

    async def ensure_partition_range(self, start_date: date, end_date: date) -> list[str]: ...

    async def count_future_partitions(
        self, table_schema: str, table_name: str, ref_date: date
    ) -> int: ...


class UnitOfWork(Protocol):
    async def __aenter__(self) -> UnitOfWork: ...

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...
