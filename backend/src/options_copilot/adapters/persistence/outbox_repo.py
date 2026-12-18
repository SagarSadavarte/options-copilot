"""PostgreSQL OutboxRepository (T-014: INSERT-only add without SQL RETURNING)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from options_copilot.adapters.persistence.market_data_repo import to_jsonable
from options_copilot.adapters.persistence.tables import outbox_events_table
from options_copilot.core.canonical.enums import OutboxStatus
from options_copilot.core.canonical.models import OutboxEvent


class PostgresOutboxRepository:
    """Async PostgreSQL outbox repository (relay claim/mark methods added in T-015)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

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
