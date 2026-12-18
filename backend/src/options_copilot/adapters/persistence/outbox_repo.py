"""PostgreSQL OutboxRepository and DedupeRepository (T-014, T-015)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import CursorResult, RowMapping, and_, bindparam, insert, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from options_copilot.adapters.persistence.market_data_repo import to_jsonable
from options_copilot.adapters.persistence.tables import (
    outbox_events_table,
    processed_events_table,
)
from options_copilot.core.canonical.enums import OutboxStatus
from options_copilot.core.canonical.models import ClaimedOutboxEvent, OutboxEvent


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
        publish_timeout_ms: int | None = None,
        lease_duration_ms: int | None = None,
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
        if not (self._lock_timeout_ms < self._idle_in_tx_timeout_ms):
            raise ValueError(
                "lock_timeout_ms must be strictly less than idle_in_transaction_session_timeout_ms"
            )
        if not (self._statement_timeout_ms < self._idle_in_tx_timeout_ms):
            raise ValueError(
                "statement_timeout_ms must be strictly less than "
                "idle_in_transaction_session_timeout_ms"
            )
        if publish_timeout_ms is not None and lease_duration_ms is not None:
            pub_ms = _validate_positive_int("publish_timeout_ms", publish_timeout_ms)
            lease_ms = _validate_positive_int("lease_duration_ms", lease_duration_ms)
            if not (pub_ms < lease_ms):
                raise ValueError("publish_timeout_ms must be strictly less than lease_duration_ms")

    async def _apply_local_timeouts(self) -> None:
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

    async def claim_pending(
        self,
        now_utc: datetime,
        batch_size: int,
        *,
        worker_id: str,
        lease_duration: timedelta,
    ) -> Sequence[ClaimedOutboxEvent]:
        if batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")
        if not worker_id.strip():
            raise ValueError("worker_id must not be empty")
        if lease_duration.total_seconds() <= 0:
            raise ValueError("lease_duration must be positive")
        if now_utc.tzinfo is None or now_utc.utcoffset() is None:
            raise ValueError("now_utc must be timezone-aware")
        now_utc = now_utc.astimezone(UTC)

        await self._apply_local_timeouts()

        t = outbox_events_table
        stmt = (
            select(t)
            .where(
                or_(
                    and_(
                        t.c.status == OutboxStatus.PENDING.value,
                        t.c.next_attempt_at_utc <= now_utc,
                    ),
                    and_(
                        t.c.status == OutboxStatus.PROCESSING.value,
                        t.c.locked_until_utc <= text("clock_timestamp()"),
                    ),
                )
            )
            .order_by(t.c.occurred_at_utc.asc(), t.c.event_id.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        rows = (await self._session.execute(stmt)).mappings().all()
        if not rows:
            return []

        lease_seconds = lease_duration.total_seconds()
        claimed: list[ClaimedOutboxEvent] = []
        for row in rows:
            lease_token = uuid4()
            event = _row_to_outbox_event(row)
            upd = (
                update(t)
                .where(t.c.event_id == event.event_id)
                .values(
                    status=OutboxStatus.PROCESSING.value,
                    lease_token=lease_token,
                    locked_by=worker_id,
                    locked_until_utc=text(
                        "clock_timestamp() + make_interval(secs => :lease_seconds)"
                    ).bindparams(bindparam("lease_seconds", value=lease_seconds)),
                )
            )
            await self._session.execute(upd)
            locked_until = (
                await self._session.execute(
                    select(t.c.locked_until_utc).where(t.c.event_id == event.event_id)
                )
            ).scalar_one()
            locked_until = locked_until.astimezone(UTC)
            claimed.append(
                ClaimedOutboxEvent(
                    event=event,
                    lease_token=lease_token,
                    locked_by=worker_id,
                    locked_until_utc=locked_until,
                )
            )
        return claimed

    async def mark_published(
        self, event_id: UUID, published_at_utc: datetime, *, lease_token: UUID
    ) -> bool:
        await self._apply_local_timeouts()
        t = outbox_events_table
        stmt = (
            update(t)
            .where(
                t.c.event_id == event_id,
                t.c.status == OutboxStatus.PROCESSING.value,
                t.c.lease_token == lease_token,
                t.c.locked_until_utc > text("clock_timestamp()"),
            )
            .values(
                status=OutboxStatus.PUBLISHED.value,
                published_at_utc=published_at_utc,
                lease_token=None,
                locked_by=None,
                locked_until_utc=None,
            )
        )
        result = cast(CursorResult[Any], await self._session.execute(stmt))
        return bool(result.rowcount == 1)

    async def mark_retry(
        self,
        event_id: UUID,
        attempts: int,
        next_attempt_at_utc: datetime,
        last_error: str,
        *,
        lease_token: UUID,
    ) -> bool:
        await self._apply_local_timeouts()
        t = outbox_events_table
        stmt = (
            update(t)
            .where(
                t.c.event_id == event_id,
                t.c.status == OutboxStatus.PROCESSING.value,
                t.c.lease_token == lease_token,
                t.c.locked_until_utc > text("clock_timestamp()"),
            )
            .values(
                status=OutboxStatus.PENDING.value,
                attempts=attempts,
                next_attempt_at_utc=next_attempt_at_utc,
                last_error=last_error,
                lease_token=None,
                locked_by=None,
                locked_until_utc=None,
            )
        )
        result = cast(CursorResult[Any], await self._session.execute(stmt))
        return bool(result.rowcount == 1)

    async def mark_dead_letter(
        self, event_id: UUID, attempts: int, last_error: str, *, lease_token: UUID
    ) -> bool:
        await self._apply_local_timeouts()
        t = outbox_events_table
        stmt = (
            update(t)
            .where(
                t.c.event_id == event_id,
                t.c.status == OutboxStatus.PROCESSING.value,
                t.c.lease_token == lease_token,
                t.c.locked_until_utc > text("clock_timestamp()"),
            )
            .values(
                status=OutboxStatus.DEAD_LETTER.value,
                attempts=attempts,
                last_error=last_error,
                lease_token=None,
                locked_by=None,
                locked_until_utc=None,
            )
        )
        result = cast(CursorResult[Any], await self._session.execute(stmt))
        return bool(result.rowcount == 1)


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
