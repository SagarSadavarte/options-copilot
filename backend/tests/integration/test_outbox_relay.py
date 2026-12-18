"""Integration tests for outbox relay persistence, SKIP LOCKED, SET LOCAL, and dedupe (T-015)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from options_copilot.adapters.messaging.noop_publisher import NoopEventPublisher
from options_copilot.adapters.persistence.audit_repo import PostgresAuditLogRepository
from options_copilot.adapters.persistence.engine import (
    create_async_db_engine,
    create_session_factory,
)
from options_copilot.adapters.persistence.outbox_repo import (
    PostgresDedupeRepository,
    PostgresOutboxRepository,
)
from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
from options_copilot.application.outbox_relay import OutboxRelayService
from options_copilot.core.canonical.enums import OutboxStatus
from options_copilot.core.canonical.models import OutboxEvent
from tests.integration.conftest import MemberLogins, run_alembic

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
LEASE = timedelta(seconds=30)


@pytest.fixture(scope="module")
def relay_env(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> tuple[str, MemberLogins]:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)

    async def _ensure_audit_partition() -> None:
        w_eng = create_async_db_engine(logins.worker_url)
        try:
            async with w_eng.begin() as conn:
                await conn.execute(
                    text("SELECT system.ensure_monthly_partitions(:d, 0)"),
                    {"d": date(2026, 6, 15)},
                )
        finally:
            await w_eng.dispose()

    asyncio.run(_ensure_audit_partition())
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
                claimed = await repo.claim_pending(
                    NOW, batch_size=5, worker_id="w1", lease_duration=LEASE
                )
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

            # Verify fractional millisecond precision (e.g. 5.5s -> 5500ms, 5.25s -> 5250ms).
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow3:
                ms_repo = PostgresOutboxRepository(
                    uow3.session,
                    lock_timeout_ms=5500,
                    statement_timeout_ms=5250,
                    idle_in_transaction_session_timeout_ms=6000,
                )
                await ms_repo.claim_pending(NOW, batch_size=1, worker_id="w1", lease_duration=LEASE)
                assert (
                    await uow3.session.execute(text("SHOW lock_timeout"))
                ).scalar_one() == "5500ms"
                assert (
                    await uow3.session.execute(text("SHOW statement_timeout"))
                ).scalar_one() == "5250ms"
                assert (
                    await uow3.session.execute(text("SHOW idle_in_transaction_session_timeout"))
                ).scalar_one() == "6s"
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
                    NOW, batch_size=2, worker_id="w1", lease_duration=LEASE
                )
                batch2 = await PostgresOutboxRepository(uow2.session).claim_pending(
                    NOW, batch_size=2, worker_id="w2", lease_duration=LEASE
                )
                batch3 = await PostgresOutboxRepository(uow3.session).claim_pending(
                    NOW, batch_size=2, worker_id="w3", lease_duration=LEASE
                )

                ids1 = [c.event.event_id for c in batch1]
                ids2 = [c.event.event_id for c in batch2]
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
                claimed = await repo.claim_pending(
                    NOW, batch_size=10, worker_id="w1", lease_duration=LEASE
                )
                assert [c.event.event_id for c in claimed] == [
                    ev_pub.event_id,
                    ev_retry.event_id,
                    ev_dlq.event_id,
                ]
                tok_pub, tok_retry, tok_dlq = (c.lease_token for c in claimed)
                assert (
                    await repo.mark_published(ev_pub.event_id, published_at, lease_token=tok_pub)
                    is True
                )
                assert (
                    await repo.mark_retry(
                        ev_retry.event_id,
                        2,
                        next_retry_at,
                        "transient timeout",
                        lease_token=tok_retry,
                    )
                    is True
                )
                assert (
                    await repo.mark_dead_letter(
                        ev_dlq.event_id, 5, "permanent 400", lease_token=tok_dlq
                    )
                    is True
                )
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
                assert (
                    await PostgresOutboxRepository(uow.session).claim_pending(
                        NOW, 10, worker_id="w1", lease_duration=LEASE
                    )
                    == []
                )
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


class _MutableClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now_utc(self) -> datetime:
        return self.current

    def today_utc(self) -> date:
        return self.current.date()


def test_relay_backoff_retries_then_dead_letters_with_audit(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """AC-011: Failures retry with exponential backoff; max_attempts writes DLQ + audit row."""
    admin_url, logins = relay_env
    event = _make_event()
    clock = _MutableClock(NOW)

    class _AlwaysFailingPublisher:
        async def publish(self, ev: OutboxEvent) -> None:
            raise RuntimeError("broker down password=secret_pw_123")

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [event])

        r_eng = create_async_db_engine(logins.relay_url)
        a_eng = create_async_engine(admin_url)
        factory = create_session_factory(r_eng)
        service = OutboxRelayService(
            uow_factory=lambda: AsyncSqlAlchemyUnitOfWork(factory),
            outbox_repo_factory=lambda uow: PostgresOutboxRepository(uow.session),
            audit_repo_factory=lambda uow: PostgresAuditLogRepository(uow.session),
            publisher=_AlwaysFailingPublisher(),
            clock=clock,
            max_attempts=3,
            jitter_fn=lambda lo, _hi: lo,
        )
        try:
            # Attempt 1 -> retry at NOW + 2s
            assert await service.poll_once() == 1
            # Not eligible before next_attempt_at_utc
            assert await service.poll_once() == 0

            clock.current = NOW + timedelta(seconds=2)
            # Attempt 2 -> retry at NOW + 2s + 4s
            assert await service.poll_once() == 1

            async with a_eng.connect() as conn:
                mid = (
                    await conn.execute(
                        text(
                            "SELECT status, attempts, next_attempt_at_utc, last_error "
                            "FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": event.event_id},
                    )
                ).one()
                assert mid[0] == "PENDING"
                assert mid[1] == 2
                assert mid[2] == NOW + timedelta(seconds=6)
                assert "secret_pw_123" not in mid[3]

            # Attempt 3 (max_attempts) -> DEAD_LETTER + OUTBOX_DEAD_LETTER audit row
            clock.current = NOW + timedelta(seconds=6)
            assert await service.poll_once() == 1

            async with a_eng.connect() as conn:
                dlq = (
                    await conn.execute(
                        text(
                            "SELECT status, attempts, last_error "
                            "FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": event.event_id},
                    )
                ).one()
                assert dlq[0] == "DEAD_LETTER"
                assert dlq[1] == 3
                assert "secret_pw_123" not in dlq[2]

                audit = (
                    await conn.execute(
                        text(
                            "SELECT category, correlation_id, status, details->>'event_id' "
                            "FROM system.audit_log "
                            "WHERE category = 'OUTBOX_DEAD_LETTER' "
                            "AND details->>'event_id' = :eid"
                        ),
                        {"eid": str(event.event_id)},
                    )
                ).one()
                assert audit == (
                    "OUTBOX_DEAD_LETTER",
                    "corr-relay",
                    "DEAD_LETTER",
                    str(event.event_id),
                )
        finally:
            await r_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())


def test_relay_dead_letter_and_audit_are_atomic_on_audit_failure(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """AC-018: If audit_repo.append fails, Tx 2 rolls back; row stays PROCESSING until reclaim."""
    admin_url, logins = relay_env
    event = _make_event(attempts=4)
    clock = _MutableClock(NOW)
    should_fail_audit = {"value": True}
    metrics: list[tuple[str, float]] = []

    class _FailPublisher:
        async def publish(self, ev: OutboxEvent) -> None:
            raise RuntimeError("boom")

    class _FlakyAuditRepo:
        def __init__(self, inner: PostgresAuditLogRepository) -> None:
            self._inner = inner

        async def append(self, entry: object) -> UUID:
            if should_fail_audit["value"]:
                raise RuntimeError("audit write failed")
            return await self._inner.append(entry)  # type: ignore[arg-type]

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [event])

        r_eng = create_async_db_engine(logins.relay_url)
        a_eng = create_async_engine(admin_url)
        factory = create_session_factory(r_eng)
        service = OutboxRelayService(
            uow_factory=lambda: AsyncSqlAlchemyUnitOfWork(factory),
            outbox_repo_factory=lambda uow: PostgresOutboxRepository(uow.session),
            audit_repo_factory=lambda uow: _FlakyAuditRepo(PostgresAuditLogRepository(uow.session)),  # type: ignore[arg-type,return-value]
            publisher=_FailPublisher(),
            clock=clock,
            max_attempts=5,
            lease_duration_seconds=30.0,
            on_metric=lambda name, val: metrics.append((name, val)),
        )
        try:
            assert await service.poll_once() == 1
            assert ("dead_letter_audit_failure", 1) in metrics

            async with a_eng.connect() as conn:
                row = (
                    await conn.execute(
                        text(
                            "SELECT status, attempts FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": event.event_id},
                    )
                ).one()
                assert row == ("PROCESSING", 4)

            # Before lease expiry, naturally rate-limited (no spin loop).
            assert await service.poll_once() == 0

            # Restore audit sink and expire the lease in PostgreSQL -> atomic DLQ + audit succeeds.
            should_fail_audit["value"] = False
            async with a_eng.begin() as conn:
                await conn.execute(
                    text(
                        "UPDATE system.outbox_events "
                        "SET locked_until_utc = clock_timestamp() "
                        "WHERE event_id = :id"
                    ),
                    {"id": event.event_id},
                )
            assert await service.poll_once() == 1

            async with a_eng.connect() as conn:
                row_after = (
                    await conn.execute(
                        text(
                            "SELECT status, attempts, lease_token "
                            "FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": event.event_id},
                    )
                ).one()
                assert row_after == ("DEAD_LETTER", 5, None)
                audit_cnt = await conn.scalar(
                    text(
                        "SELECT COUNT(*) FROM system.audit_log "
                        "WHERE category = 'OUTBOX_DEAD_LETTER' AND details->>'event_id' = :eid"
                    ),
                    {"eid": str(event.event_id)},
                )
                assert audit_cnt == 1
        finally:
            await r_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())


def test_relay_crash_between_publish_and_mark_deduplicated(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """AC-011: Crash after publish before mark_published redelivers; consumer dedupes once."""
    admin_url, logins = relay_env
    event = _make_event()
    side_effects: list[UUID] = []
    deliveries: list[UUID] = []
    fail_mark_once = {"should_fail": True}

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [event])

        r_eng = create_async_db_engine(logins.relay_url)
        a_eng = create_async_engine(admin_url)
        factory = create_session_factory(r_eng)

        class _IdempotentConsumerPublisher:
            async def publish(self, ev: OutboxEvent) -> None:
                deliveries.append(ev.event_id)
                async with AsyncSqlAlchemyUnitOfWork(factory) as c_uow:
                    dedupe = PostgresDedupeRepository(c_uow.session)
                    if await dedupe.try_record_processed(ev.event_id, "consumer-1", NOW):
                        side_effects.append(ev.event_id)
                    await c_uow.commit()

        clock = _MutableClock(NOW)

        class _CrashOnFirstMarkRepo(PostgresOutboxRepository):
            async def mark_published(
                self, event_id: UUID, published_at_utc: datetime, *, lease_token: UUID
            ) -> bool:
                if fail_mark_once["should_fail"]:
                    fail_mark_once["should_fail"] = False
                    raise RuntimeError("simulated relay crash before mark")
                return await super().mark_published(
                    event_id, published_at_utc, lease_token=lease_token
                )

        service = OutboxRelayService(
            uow_factory=lambda: AsyncSqlAlchemyUnitOfWork(factory),
            outbox_repo_factory=lambda uow: _CrashOnFirstMarkRepo(uow.session),
            audit_repo_factory=lambda uow: PostgresAuditLogRepository(uow.session),
            publisher=_IdempotentConsumerPublisher(),
            clock=clock,
            lease_duration_seconds=30.0,
        )
        try:
            with pytest.raises(RuntimeError, match="simulated relay crash"):
                await service.poll_once()

            # Tx 2 rolled back: row stays PROCESSING until lease expires; side effect ran once.
            assert deliveries == [event.event_id]
            assert side_effects == [event.event_id]
            assert await service.poll_once() == 0

            # Expire the lease in PostgreSQL; next poll reclaims and redelivers (same event_id).
            async with a_eng.begin() as conn:
                await conn.execute(
                    text(
                        "UPDATE system.outbox_events "
                        "SET locked_until_utc = clock_timestamp() "
                        "WHERE event_id = :id"
                    ),
                    {"id": event.event_id},
                )
            assert await service.poll_once() == 1
            assert deliveries == [event.event_id, event.event_id]
            assert side_effects == [event.event_id]

            async with a_eng.connect() as conn:
                row = (
                    await conn.execute(
                        text(
                            "SELECT status, published_at_utc "
                            "FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": event.event_id},
                    )
                ).one()
                assert row == ("PUBLISHED", NOW)
        finally:
            await r_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())


def test_relay_timeout_treated_as_retryable(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """AC-011: TimeoutError from asyncio.wait_for retries the event instead of dead-lettering."""
    admin_url, logins = relay_env
    event = _make_event()

    class _HangingPublisher:
        async def publish(self, ev: OutboxEvent) -> None:
            await asyncio.Future()

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [event])

        r_eng = create_async_db_engine(logins.relay_url)
        a_eng = create_async_engine(admin_url)
        factory = create_session_factory(r_eng)
        service = OutboxRelayService(
            uow_factory=lambda: AsyncSqlAlchemyUnitOfWork(factory),
            outbox_repo_factory=lambda uow: PostgresOutboxRepository(uow.session),
            audit_repo_factory=lambda uow: PostgresAuditLogRepository(uow.session),
            publisher=_HangingPublisher(),
            clock=_MutableClock(NOW),
            publish_timeout_seconds=0.01,
            jitter_fn=lambda lo, _hi: lo,
        )
        try:
            assert await service.poll_once() == 1

            async with a_eng.connect() as conn:
                row = (
                    await conn.execute(
                        text(
                            "SELECT status, attempts, next_attempt_at_utc, last_error "
                            "FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": event.event_id},
                    )
                ).one()
                assert row[0] == "PENDING"
                assert row[1] == 1
                assert row[2] == NOW + timedelta(seconds=2)
                assert "TimeoutError" in row[3]
        finally:
            await r_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())


def test_relay_per_event_isolation_no_batch_rollback(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """AC-017: Crash while finalizing E2 does not roll back E1's PUBLISHED commit."""
    admin_url, logins = relay_env
    e1 = _make_event(occurred_at_utc=NOW - timedelta(seconds=2))
    e2 = _make_event(occurred_at_utc=NOW - timedelta(seconds=1))

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [e1, e2])

        r_eng = create_async_db_engine(logins.relay_url)
        a_eng = create_async_engine(admin_url)
        factory = create_session_factory(r_eng)

        class _CrashOnSecondRepo(PostgresOutboxRepository):
            async def mark_published(
                self, event_id: UUID, published_at_utc: datetime, *, lease_token: UUID
            ) -> bool:
                if event_id == e2.event_id:
                    raise RuntimeError("crash on e2")
                return await super().mark_published(
                    event_id, published_at_utc, lease_token=lease_token
                )

        service = OutboxRelayService(
            uow_factory=lambda: AsyncSqlAlchemyUnitOfWork(factory),
            outbox_repo_factory=lambda uow: _CrashOnSecondRepo(uow.session),
            audit_repo_factory=lambda uow: PostgresAuditLogRepository(uow.session),
            publisher=NoopEventPublisher(),
            clock=_MutableClock(NOW),
            batch_size=10,
        )
        try:
            with pytest.raises(RuntimeError, match="crash on e2"):
                await service.poll_once()

            async with a_eng.connect() as conn:
                rows = dict(
                    (
                        await conn.execute(
                            text(
                                "SELECT event_id, status FROM system.outbox_events "
                                "WHERE event_id IN (:a, :b)"
                            ),
                            {"a": e1.event_id, "b": e2.event_id},
                        )
                    ).all()
                )
                assert rows == {e1.event_id: "PUBLISHED", e2.event_id: "PROCESSING"}
        finally:
            await r_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())


def test_relay_no_row_lock_held_during_publish(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """AC-018: Claim tx is committed before publish(); no FOR UPDATE lock held during publish."""
    admin_url, logins = relay_env
    event = _make_event()
    observed: dict[str, object] = {}

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [event])

        r_eng = create_async_db_engine(logins.relay_url)
        probe_eng = create_async_db_engine(logins.relay_url)
        factory = create_session_factory(r_eng)

        class _InspectingPublisher:
            async def publish(self, ev: OutboxEvent) -> None:
                async with probe_eng.begin() as conn:
                    # FOR UPDATE NOWAIT would raise LockNotAvailableError (55P03) if locked.
                    row = (
                        await conn.execute(
                            text(
                                "SELECT status, lease_token FROM system.outbox_events "
                                "WHERE event_id = :id FOR UPDATE NOWAIT"
                            ),
                            {"id": ev.event_id},
                        )
                    ).one()
                    observed["status"] = row[0]
                    observed["has_token"] = row[1] is not None

        service = OutboxRelayService(
            uow_factory=lambda: AsyncSqlAlchemyUnitOfWork(factory),
            outbox_repo_factory=lambda uow: PostgresOutboxRepository(uow.session),
            audit_repo_factory=lambda uow: PostgresAuditLogRepository(uow.session),
            publisher=_InspectingPublisher(),
            clock=_MutableClock(NOW),
        )
        try:
            assert await service.poll_once() == 1
            assert observed == {"status": "PROCESSING", "has_token": True}
        finally:
            await r_eng.dispose()
            await probe_eng.dispose()

    asyncio.run(_run())


def test_lease_reclaim_and_stale_worker_fencing(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """AC-018: Expired lease is reclaimed with new token & same event_id; stale worker fenced."""
    admin_url, logins = relay_env
    event = _make_event()

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [event])

        r_eng = create_async_db_engine(logins.relay_url)
        a_eng = create_async_engine(admin_url)
        factory = create_session_factory(r_eng)
        try:
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow1:
                c1 = await PostgresOutboxRepository(uow1.session).claim_pending(
                    NOW, 5, worker_id="w1", lease_duration=LEASE
                )
                await uow1.commit()
            assert len(c1) == 1
            tok1 = c1[0].lease_token

            # Expire the DB-authoritative lease exactly at clock_timestamp().
            async with a_eng.begin() as conn:
                await conn.execute(
                    text(
                        "UPDATE system.outbox_events "
                        "SET locked_until_utc = clock_timestamp() "
                        "WHERE event_id = :id"
                    ),
                    {"id": event.event_id},
                )

            # W2 reclaims at expiry with a new lease_token and same event_id.
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow3:
                c2 = await PostgresOutboxRepository(uow3.session).claim_pending(
                    NOW + timedelta(seconds=30), 5, worker_id="w2", lease_duration=LEASE
                )
                await uow3.commit()
            assert len(c2) == 1
            assert c2[0].event.event_id == event.event_id
            assert c2[0].lease_token != tok1

            # Stale W1 finalization is rejected (returns False); W2 succeeds (returns True).
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow4:
                repo4 = PostgresOutboxRepository(uow4.session)
                assert (
                    await repo4.mark_published(
                        event.event_id, NOW + timedelta(seconds=31), lease_token=tok1
                    )
                    is False
                )
                assert (
                    await repo4.mark_published(
                        event.event_id,
                        NOW + timedelta(seconds=31),
                        lease_token=c2[0].lease_token,
                    )
                    is True
                )
                await uow4.commit()
        finally:
            await r_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())


def test_claim_pending_equal_timestamp_tie_breaker(
    relay_env: tuple[str, MemberLogins],
) -> None:
    """AC-026: Identical occurred_at_utc orders deterministically by event_id ASC."""
    admin_url, logins = relay_env
    id_low = UUID("00000000-0000-4000-8000-000000000001")
    id_high = UUID("00000000-0000-4000-8000-000000000002")
    e_high = _make_event(event_id=id_high, occurred_at_utc=NOW)
    e_low = _make_event(event_id=id_low, occurred_at_utc=NOW)

    async def _run() -> None:
        await _truncate_outbox_tables(admin_url)
        await _seed_events(logins.worker_url, [e_high, e_low])

        r_eng = create_async_db_engine(logins.relay_url)
        factory = create_session_factory(r_eng)
        try:
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow:
                claimed = await PostgresOutboxRepository(uow.session).claim_pending(
                    NOW, 10, worker_id="w1", lease_duration=LEASE
                )
                assert [c.event.event_id for c in claimed] == [id_low, id_high]
        finally:
            await r_eng.dispose()

    asyncio.run(_run())
