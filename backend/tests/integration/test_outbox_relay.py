"""Integration tests for outbox relay persistence, SKIP LOCKED, SET LOCAL, and dedupe (T-015)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from options_copilot.adapters.messaging.noop_publisher import NoopEventPublisher
from options_copilot.adapters.persistence.engine import (
    create_async_db_engine,
    create_session_factory,
)
from options_copilot.adapters.persistence.outbox_repo import (
    PostgresDedupeRepository,
    PostgresOutboxRepository,
)
from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
from options_copilot.core.canonical.enums import OutboxStatus
from options_copilot.core.canonical.models import OutboxEvent
from tests.integration.conftest import MemberLogins, run_alembic

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def relay_env(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> tuple[str, MemberLogins]:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)
    return postgres_admin_url, logins


def _make_event(
    *,
    event_id: UUID | None = None,
    occurred_at_utc: datetime = NOW,
    next_attempt_at_utc: datetime | None = None,
    status: OutboxStatus = OutboxStatus.PENDING,
    attempts: int = 0,
) -> OutboxEvent:
    eid = event_id or uuid4()
    return OutboxEvent(
        event_id=eid,
        tenant_id=None,
        aggregate_type="Underlying",
        aggregate_id=str(uuid4()),
        event_type="UnderlyingUpdated",
        event_version=1,
        payload={"seq": str(eid)},
        headers={"correlation_id": "corr-relay"},
        occurred_at_utc=occurred_at_utc,
        status=status,
        attempts=attempts,
        next_attempt_at_utc=next_attempt_at_utc or occurred_at_utc,
        published_at_utc=None,
        last_error=None,
    )


async def _truncate_outbox_tables(admin_url: str) -> None:
    a_eng = create_async_engine(admin_url)
    try:
        async with a_eng.begin() as conn:
            await conn.execute(text("TRUNCATE system.outbox_events, system.processed_events"))
    finally:
        await a_eng.dispose()


async def _seed_events(worker_url: str, events: list[OutboxEvent]) -> None:
    w_eng = create_async_db_engine(worker_url)
    try:
        async with AsyncSqlAlchemyUnitOfWork(create_session_factory(w_eng)) as uow:
            repo = PostgresOutboxRepository(uow.session)
            for event in events:
                await repo.add(event)
            await uow.commit()
    finally:
        await w_eng.dispose()


def test_claim_pending_sets_transaction_local_timeouts(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """design.md §10 & §13: claim_pending sets SET LOCAL timeouts and does not leak them."""
    admin_url, logins = relay_env

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        r_eng = create_async_db_engine(logins.relay_url)
        factory = create_session_factory(r_eng)
        try:
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow:
                repo = PostgresOutboxRepository(uow.session)
                claimed = await repo.claim_pending(NOW, batch_size=5)
                assert claimed == []

                lock_t = (await uow.session.execute(text("SHOW lock_timeout"))).scalar_one()
                stmt_t = (await uow.session.execute(text("SHOW statement_timeout"))).scalar_one()
                idle_t = (
                    await uow.session.execute(text("SHOW idle_in_transaction_session_timeout"))
                ).scalar_one()
                assert lock_t == "10s"
                assert stmt_t == "10s"
                assert idle_t == "15s"
                await uow.commit()

            # Verify timeouts are transaction-local and reset on a subsequent transaction.
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow2:
                lock_after = (await uow2.session.execute(text("SHOW lock_timeout"))).scalar_one()
                stmt_after = (
                    await uow2.session.execute(text("SHOW statement_timeout"))
                ).scalar_one()
                idle_after = (
                    await uow2.session.execute(text("SHOW idle_in_transaction_session_timeout"))
                ).scalar_one()
                assert lock_after == "0"
                assert stmt_after == "0"
                assert idle_after == "0"
        finally:
            await r_eng.dispose()

    asyncio.run(_run())


def test_claim_pending_skip_locked_disjoint_and_ordered(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """Concurrent svc_relay_login transactions claim disjoint sets ordered by occurred_at_utc."""
    admin_url, logins = relay_env
    e1 = _make_event(occurred_at_utc=NOW - timedelta(seconds=40))
    e2 = _make_event(occurred_at_utc=NOW - timedelta(seconds=30))
    e3 = _make_event(occurred_at_utc=NOW - timedelta(seconds=20))
    e4 = _make_event(occurred_at_utc=NOW - timedelta(seconds=10))
    future = _make_event(
        occurred_at_utc=NOW - timedelta(seconds=5),
        next_attempt_at_utc=NOW + timedelta(seconds=60),
    )

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [e3, e1, future, e4, e2])

        r_eng = create_async_db_engine(logins.relay_url)
        factory = create_session_factory(r_eng)
        try:
            async with (
                AsyncSqlAlchemyUnitOfWork(factory) as uow1,
                AsyncSqlAlchemyUnitOfWork(factory) as uow2,
                AsyncSqlAlchemyUnitOfWork(factory) as uow3,
            ):
                batch1 = await PostgresOutboxRepository(uow1.session).claim_pending(
                    NOW, batch_size=2
                )
                batch2 = await PostgresOutboxRepository(uow2.session).claim_pending(
                    NOW, batch_size=2
                )
                batch3 = await PostgresOutboxRepository(uow3.session).claim_pending(
                    NOW, batch_size=2
                )

                ids1 = [ev.event_id for ev in batch1]
                ids2 = [ev.event_id for ev in batch2]
                assert ids1 == [e1.event_id, e2.event_id]
                assert ids2 == [e3.event_id, e4.event_id]
                assert set(ids1).isdisjoint(set(ids2))
                assert batch3 == []
                assert future.event_id not in set(ids1) | set(ids2)
        finally:
            await r_eng.dispose()

    asyncio.run(_run())


def test_mark_published_retry_and_dead_letter(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """Relay updates status, attempts, next_attempt_at_utc, published_at_utc, and last_error."""
    admin_url, logins = relay_env
    ev_pub = _make_event(occurred_at_utc=NOW - timedelta(seconds=3))
    ev_retry = _make_event(occurred_at_utc=NOW - timedelta(seconds=2))
    ev_dlq = _make_event(occurred_at_utc=NOW - timedelta(seconds=1))
    published_at = NOW + timedelta(seconds=1)
    next_retry_at = NOW + timedelta(seconds=4)

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [ev_pub, ev_retry, ev_dlq])

        r_eng = create_async_db_engine(logins.relay_url)
        a_eng = create_async_engine(admin_url)
        try:
            async with AsyncSqlAlchemyUnitOfWork(create_session_factory(r_eng)) as uow:
                repo = PostgresOutboxRepository(uow.session)
                claimed = await repo.claim_pending(NOW, batch_size=10)
                assert [c.event_id for c in claimed] == [
                    ev_pub.event_id,
                    ev_retry.event_id,
                    ev_dlq.event_id,
                ]
                await repo.mark_published(ev_pub.event_id, published_at)
                await repo.mark_retry(ev_retry.event_id, 2, next_retry_at, "transient timeout")
                await repo.mark_dead_letter(ev_dlq.event_id, 5, "permanent 400")
                await uow.commit()

            async with a_eng.connect() as conn:
                pub_row = (
                    await conn.execute(
                        text(
                            "SELECT status, published_at_utc, attempts "
                            "FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": ev_pub.event_id},
                    )
                ).one()
                assert pub_row == ("PUBLISHED", published_at, 0)

                retry_row = (
                    await conn.execute(
                        text(
                            "SELECT status, attempts, next_attempt_at_utc, last_error "
                            "FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": ev_retry.event_id},
                    )
                ).one()
                assert retry_row == ("PENDING", 2, next_retry_at, "transient timeout")

                dlq_row = (
                    await conn.execute(
                        text(
                            "SELECT status, attempts, last_error "
                            "FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": ev_dlq.event_id},
                    )
                ).one()
                assert dlq_row == ("DEAD_LETTER", 5, "permanent 400")

            # Neither published, dead-lettered, nor future-scheduled retry row is claimed at NOW.
            async with AsyncSqlAlchemyUnitOfWork(create_session_factory(r_eng)) as uow:
                assert await PostgresOutboxRepository(uow.session).claim_pending(NOW, 10) == []
        finally:
            await r_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())


def test_dedupe_repository_idempotent_and_concurrency_safe(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """try_record_processed returns True once and False on sequential or concurrent duplicates."""
    admin_url, logins = relay_env
    event_id = uuid4()
    concurrent_id = uuid4()

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        r_eng = create_async_db_engine(logins.relay_url)
        factory = create_session_factory(r_eng)
        try:
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow:
                dedupe = PostgresDedupeRepository(uow.session)
                assert await dedupe.try_record_processed(event_id, "consumer-a", NOW) is True
                assert await dedupe.try_record_processed(event_id, "consumer-a", NOW) is False
                # Different consumer name for the same event_id is recorded independently.
                assert await dedupe.try_record_processed(event_id, "consumer-b", NOW) is True
                await uow.commit()

            async def _attempt() -> bool:
                async with AsyncSqlAlchemyUnitOfWork(factory) as uow:
                    recorded = await PostgresDedupeRepository(uow.session).try_record_processed(
                        concurrent_id, "consumer-race", NOW
                    )
                    await uow.commit()
                    return recorded

            results = await asyncio.gather(_attempt(), _attempt())
            assert sorted(results) == [False, True]
        finally:
            await r_eng.dispose()

    asyncio.run(_run())


def test_noop_event_publisher_accepts_event() -> None:
    """NoopEventPublisher publishes without error."""
    publisher = NoopEventPublisher()
    asyncio.run(publisher.publish(_make_event()))
