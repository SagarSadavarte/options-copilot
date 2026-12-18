"""Integration tests for INSERT-only audit_log and outbox_events without RETURNING (AC-012)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import create_async_engine

from options_copilot.adapters.persistence.audit_repo import PostgresAuditLogRepository
from options_copilot.adapters.persistence.engine import (
    create_async_db_engine,
    create_session_factory,
)
from options_copilot.adapters.persistence.outbox_repo import PostgresOutboxRepository
from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
from options_copilot.core.canonical.enums import AuditCategory, OutboxStatus
from options_copilot.core.canonical.models import AuditEntry, OutboxEvent
from options_copilot.core.ports.persistence import AuditLogRepository
from tests.integration.conftest import MemberLogins, run_alembic

NOW = datetime(2026, 6, 15, 14, 0, tzinfo=UTC)


def _sqlstate(exc: ProgrammingError) -> str | None:
    orig = exc.orig
    if orig is None:
        return None
    state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return str(state) if state is not None else None


@pytest.fixture(scope="module")
def insert_only_env(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> tuple[str, MemberLogins]:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)

    async def _ensure_part() -> None:
        eng = create_async_engine(logins.worker_url)
        try:
            async with eng.begin() as conn:
                await conn.execute(
                    text("SELECT system.ensure_monthly_partitions(:d, 0)"),
                    {"d": date(2026, 6, 15)},
                )
        finally:
            await eng.dispose()

    asyncio.run(_ensure_part())
    return postgres_admin_url, logins


@pytest.mark.parametrize("role_key", ["api", "worker", "relay"])
def test_audit_log_insert_only_without_returning(
    insert_only_env: tuple[str, MemberLogins],
    role_key: str,
) -> None:
    """AC-012: All 3 runtime roles append audit rows without SELECT/RETURNING; R/U/D -> 42501."""
    admin_url, logins = insert_only_env
    url = getattr(logins, f"{role_key}_url")
    entry = AuditEntry(
        audit_id=uuid4(),
        timestamp_utc=NOW,
        category=AuditCategory.SYSTEM,
        market_code="us",
        profile_version="0.1.0",
        feature_version="v1",
        triggered_rules=("rule-a",),
        details={"role": role_key},
    )

    async def _run() -> None:
        eng = create_async_db_engine(url)
        admin_eng = create_async_engine(admin_url)
        try:
            async with AsyncSqlAlchemyUnitOfWork(create_session_factory(eng)) as uow:
                repo: AuditLogRepository = PostgresAuditLogRepository(uow.session)
                returned_id = await repo.append(entry)
                assert returned_id == entry.audit_id
                await uow.commit()

            # Verify via admin that exact client-generated UUID was persisted.
            async with admin_eng.connect() as conn:
                cnt = await conn.scalar(
                    text("SELECT COUNT(*) FROM system.audit_log WHERE audit_id = :id"),
                    {"id": entry.audit_id},
                )
                assert cnt == 1

            # SELECT, UPDATE, DELETE must all raise 42501.
            for stmt in (
                "SELECT 1 FROM system.audit_log LIMIT 1",
                "UPDATE system.audit_log SET status = 'x' WHERE FALSE",
                "DELETE FROM system.audit_log WHERE FALSE",
            ):
                with pytest.raises(ProgrammingError) as exc_info:
                    async with eng.begin() as conn:
                        await conn.execute(text(stmt))
                assert _sqlstate(exc_info.value) == "42501"
        finally:
            await eng.dispose()
            await admin_eng.dispose()

    asyncio.run(_run())


@pytest.mark.parametrize("role_key", ["api", "worker"])
def test_outbox_insert_only_without_returning_for_api_and_worker(
    insert_only_env: tuple[str, MemberLogins],
    role_key: str,
) -> None:
    """AC-012: app_api & app_worker add outbox rows without SELECT/RETURNING; R/U/D -> 42501."""
    admin_url, logins = insert_only_env
    url = getattr(logins, f"{role_key}_url")
    event = OutboxEvent(
        event_id=uuid4(),
        tenant_id=None,
        aggregate_type="Underlying",
        aggregate_id="agg-1",
        event_type="TestEvent",
        event_version=1,
        payload={"nested": {"k": role_key}},
        headers={"correlation_id": "c-1"},
        occurred_at_utc=NOW,
        status=OutboxStatus.PENDING,
        attempts=0,
        next_attempt_at_utc=NOW,
        published_at_utc=None,
        last_error=None,
    )

    async def _run() -> None:
        eng = create_async_db_engine(url)
        admin_eng = create_async_engine(admin_url)
        try:
            async with AsyncSqlAlchemyUnitOfWork(create_session_factory(eng)) as uow:
                returned_id = await PostgresOutboxRepository(uow.session).add(event)
                assert returned_id == event.event_id
                await uow.commit()

            async with admin_eng.connect() as conn:
                cnt = await conn.scalar(
                    text("SELECT COUNT(*) FROM system.outbox_events WHERE event_id = :id"),
                    {"id": event.event_id},
                )
                assert cnt == 1

            for stmt in (
                "SELECT 1 FROM system.outbox_events LIMIT 1",
                "UPDATE system.outbox_events SET status = 'PUBLISHED' WHERE FALSE",
                "DELETE FROM system.outbox_events WHERE FALSE",
            ):
                with pytest.raises(ProgrammingError) as exc_info:
                    async with eng.begin() as conn:
                        await conn.execute(text(stmt))
                assert _sqlstate(exc_info.value) == "42501"
        finally:
            await eng.dispose()
            await admin_eng.dispose()

    asyncio.run(_run())
