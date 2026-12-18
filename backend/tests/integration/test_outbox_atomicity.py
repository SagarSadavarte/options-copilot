"""Integration tests for outbox transactional atomicity (REQ-013, AC-010)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from options_copilot.adapters.persistence.engine import (
    create_async_db_engine,
    create_session_factory,
)
from options_copilot.adapters.persistence.market_data_repo import PostgresMarketDataRepository
from options_copilot.adapters.persistence.outbox_repo import PostgresOutboxRepository
from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
from options_copilot.core.canonical.enums import (
    InstrumentClass,
    OutboxStatus,
    UnderlyingStatus,
)
from options_copilot.core.canonical.models import OutboxEvent, Underlying
from tests.integration.conftest import MemberLogins, run_alembic

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def atomicity_env(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> tuple[str, MemberLogins]:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)
    return postgres_admin_url, logins


def _make_pair() -> tuple[Underlying, OutboxEvent]:
    uid = uuid4()
    eid = uuid4()
    underlying = Underlying(
        underlying_id=uid,
        market_code="us",
        ticker=f"O{uuid4().hex[:4].upper()}",
        instrument_class=InstrumentClass.EQUITY,
        currency="USD",
        status=UnderlyingStatus.ACTIVE,
        effective_start_date=date(2026, 1, 1),
        effective_end_date=None,
        predecessor_id=None,
        known_at_ts_utc=NOW,
    )
    event = OutboxEvent(
        event_id=eid,
        tenant_id=None,
        aggregate_type="Underlying",
        aggregate_id=str(uid),
        event_type="UnderlyingCreated",
        event_version=1,
        payload={"ticker": underlying.ticker},
        headers={"correlation_id": "corr-1"},
        occurred_at_utc=NOW,
        status=OutboxStatus.PENDING,
        attempts=0,
        next_attempt_at_utc=NOW,
        published_at_utc=None,
        last_error=None,
    )
    return underlying, event


def test_outbox_and_domain_row_commit_together(
    atomicity_env: tuple[str, MemberLogins],
) -> None:
    """AC-010: Commit persists both domain row and PENDING outbox row in one transaction."""
    admin_url, logins = atomicity_env
    underlying, event = _make_pair()

    async def _run() -> None:
        w_eng = create_async_db_engine(logins.worker_url)
        a_eng = create_async_engine(admin_url)
        try:
            async with AsyncSqlAlchemyUnitOfWork(create_session_factory(w_eng)) as uow:
                await PostgresMarketDataRepository(uow.session).insert_underlying(underlying)
                returned_id = await PostgresOutboxRepository(uow.session).add(event)
                assert returned_id == event.event_id
                await uow.commit()

            async with a_eng.connect() as conn:
                u_cnt = await conn.scalar(
                    text("SELECT COUNT(*) FROM shared.underlyings WHERE underlying_id = :id"),
                    {"id": underlying.underlying_id},
                )
                o_row = (
                    await conn.execute(
                        text(
                            "SELECT status, attempts FROM system.outbox_events WHERE event_id = :id"
                        ),
                        {"id": event.event_id},
                    )
                ).one()
                assert u_cnt == 1
                assert o_row == ("PENDING", 0)
        finally:
            await w_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())


def test_outbox_and_domain_row_roll_back_together(
    atomicity_env: tuple[str, MemberLogins],
) -> None:
    """AC-010: Exception before commit rolls back both domain row and outbox row."""
    admin_url, logins = atomicity_env
    underlying, event = _make_pair()

    async def _run() -> None:
        w_eng = create_async_db_engine(logins.worker_url)
        a_eng = create_async_engine(admin_url)
        try:
            with pytest.raises(RuntimeError, match="boom"):
                async with AsyncSqlAlchemyUnitOfWork(create_session_factory(w_eng)) as uow:
                    await PostgresMarketDataRepository(uow.session).insert_underlying(underlying)
                    await PostgresOutboxRepository(uow.session).add(event)
                    raise RuntimeError("boom")

            async with a_eng.connect() as conn:
                u_cnt = await conn.scalar(
                    text("SELECT COUNT(*) FROM shared.underlyings WHERE underlying_id = :id"),
                    {"id": underlying.underlying_id},
                )
                o_cnt = await conn.scalar(
                    text("SELECT COUNT(*) FROM system.outbox_events WHERE event_id = :id"),
                    {"id": event.event_id},
                )
                assert u_cnt == 0
                assert o_cnt == 0
        finally:
            await w_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())
