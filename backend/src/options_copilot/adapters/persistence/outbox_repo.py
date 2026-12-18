"""PostgreSQL OutboxRepository and DedupeRepository (T-014, T-015)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, RowMapping, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from options_copilot.adapters.persistence.market_data_repo import to_jsonable
from options_copilot.adapters.persistence.tables import (
    outbox_events_table,
    processed_events_table,
)
from options_copilot.core.canonical.enums import OutboxStatus
from options_copilot.core.canonical.models import OutboxEvent


def _validate_positive_int(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _row_to_outbox_event(row: RowMapping) -> OutboxEvent:
    published_at: datetime | None = row["published_at_utc"]
    return OutboxEvent(
        event_id=row["event_id"],
        tenant_id=row["tenant_id"],
        aggregate_type=row["aggregate_type"],
        aggregate_id=row["aggregate_id"],
        event_type=row["event_type"],
        event_version=row["event_version"],
        payload=row["payload"],
        headers=row["headers"],
        occurred_at_utc=row["occurred_at_utc"].astimezone(UTC),
        status=OutboxStatus(row["status"]),
        attempts=row["attempts"],
        next_attempt_at_utc=row["next_attempt_at_utc"].astimezone(UTC),
        published_at_utc=published_at.astimezone(UTC) if published_at is not None else None,
        last_error=row["last_error"],
    )


class PostgresOutboxRepository:
    """Async PostgreSQL outbox repository (insert without RETURNING; SKIP LOCKED relay claim)."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        lock_timeout_seconds: int = 10,
        statement_timeout_seconds: int = 10,
        idle_in_transaction_session_timeout_seconds: int = 15,
        lock_timeout_ms: int | None = None,
        statement_timeout_ms: int | None = None,
        idle_in_transaction_session_timeout_ms: int | None = None,
    ) -> None:
        self._session = session
        self._lock_timeout_ms = (
            _validate_positive_int("lock_timeout_ms", lock_timeout_ms)
            if lock_timeout_ms is not None
            else _validate_positive_int("lock_timeout_seconds", lock_timeout_seconds) * 1000
        )
        self._statement_timeout_ms = (
            _validate_positive_int("statement_timeout_ms", statement_timeout_ms)
            if statement_timeout_ms is not None
            else _validate_positive_int("statement_timeout_seconds", statement_timeout_seconds)
            * 1000
        )
        self._idle_in_tx_timeout_ms = (
            _validate_positive_int(
                "idle_in_transaction_session_timeout_ms",
                idle_in_transaction_session_timeout_ms,
            )
            if idle_in_transaction_session_timeout_ms is not None
            else _validate_positive_int(
                "idle_in_transaction_session_timeout_seconds",
                idle_in_transaction_session_timeout_seconds,
            )
            * 1000
        )

    async def add(self, event: OutboxEvent) -> UUID:
        # NEVER call .returning(): app_api & app_worker hold INSERT without SELECT.
        stmt = insert(outbox_events_table).values(
            event_id=event.event_id,
            tenant_id=event.tenant_id,
            aggregate_type=event.aggregate_type,
            aggregate_id=event.aggregate_id,
            event_type=event.event_type,
            event_version=event.event_version,
            payload=to_jsonable(event.payload),
            headers=to_jsonable(event.headers),
            occurred_at_utc=event.occurred_at_utc,
            status=event.status.value if event.status else OutboxStatus.PENDING.value,
            attempts=event.attempts,
            next_attempt_at_utc=event.next_attempt_at_utc,
            published_at_utc=event.published_at_utc,
            last_error=event.last_error,
        )
        await self._session.execute(stmt)
        return event.event_id

    async def claim_pending(self, now_utc: datetime, batch_size: int) -> Sequence[OutboxEvent]:
        if batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")

        # Transaction-scoped millisecond timeouts (design.md §10). PostgreSQL SET LOCAL does not
        # accept bind parameters, so validated positive integers are interpolated directly.
        await self._session.execute(text(f"SET LOCAL lock_timeout = '{self._lock_timeout_ms}ms'"))
        await self._session.execute(
            text(f"SET LOCAL statement_timeout = '{self._statement_timeout_ms}ms'")
        )
        await self._session.execute(
            text(
                f"SET LOCAL idle_in_transaction_session_timeout = '{self._idle_in_tx_timeout_ms}ms'"
            )
        )

        stmt = (
            select(outbox_events_table)
            .where(
                outbox_events_table.c.status == OutboxStatus.PENDING.value,
                outbox_events_table.c.next_attempt_at_utc <= now_utc,
            )
            .order_by(outbox_events_table.c.occurred_at_utc.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        result = await self._session.execute(stmt)
        return [_row_to_outbox_event(row) for row in result.mappings().all()]

    async def mark_published(self, event_id: UUID, published_at_utc: datetime) -> None:
        stmt = (
            update(outbox_events_table)
            .where(outbox_events_table.c.event_id == event_id)
            .values(
                status=OutboxStatus.PUBLISHED.value,
                published_at_utc=published_at_utc,
            )
        )
        await self._session.execute(stmt)

    async def mark_retry(
        self, event_id: UUID, attempts: int, next_attempt_at_utc: datetime, last_error: str
    ) -> None:
        stmt = (
            update(outbox_events_table)
            .where(outbox_events_table.c.event_id == event_id)
            .values(
                status=OutboxStatus.PENDING.value,
                attempts=attempts,
                next_attempt_at_utc=next_attempt_at_utc,
                last_error=last_error,
            )
        )
        await self._session.execute(stmt)

    async def mark_dead_letter(self, event_id: UUID, attempts: int, last_error: str) -> None:
        stmt = (
            update(outbox_events_table)
            .where(outbox_events_table.c.event_id == event_id)
            .values(
                status=OutboxStatus.DEAD_LETTER.value,
                attempts=attempts,
                last_error=last_error,
            )
        )
        await self._session.execute(stmt)


class PostgresDedupeRepository:
    """Async PostgreSQL idempotent consumer deduplication repository (T-015)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def try_record_processed(
        self, event_id: UUID, consumer_name: str, processed_at_utc: datetime
    ) -> bool:
        """Return True if newly recorded; False if already processed (concurrency-safe)."""
        stmt = (
            pg_insert(processed_events_table)
            .values(
                event_id=event_id,
                consumer_name=consumer_name,
                processed_at_utc=processed_at_utc,
            )
            .on_conflict_do_nothing(index_elements=["event_id", "consumer_name"])
        )
        result = cast(CursorResult[Any], await self._session.execute(stmt))
        return bool(result.rowcount == 1)
