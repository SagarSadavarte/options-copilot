"""Integration tests for corporate_events & dividends PIT reads with moving dates (AC-008)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from options_copilot.adapters.persistence.engine import (
    create_async_db_engine,
    create_session_factory,
)
from options_copilot.adapters.persistence.market_data_repo import PostgresMarketDataRepository
from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
from options_copilot.core.canonical.enums import (
    CorporateEventType,
    DividendStatus,
    DividendType,
    EventStatus,
    EventTiming,
    InstrumentClass,
    UnderlyingStatus,
)
from options_copilot.core.canonical.models import Underlying
from tests.integration.conftest import MemberLogins, run_alembic

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
T1 = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
T2 = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)
T3 = datetime(2026, 1, 25, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def ev_logins(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> MemberLogins:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)
    return logins


def test_corporate_events_and_dividends_pit_moving_dates_and_cancelled(
    ev_logins: MemberLogins,
) -> None:
    """AC-008: Earnings date moved & cancelled, and dividend ex_date shifted & cancelled."""
    uid = uuid4()
    underlying = Underlying(
        underlying_id=uid,
        market_code="us",
        ticker=f"E{uuid4().hex[:4].upper()}",
        instrument_class=InstrumentClass.EQUITY,
        currency="USD",
        status=UnderlyingStatus.ACTIVE,
        effective_start_date=date(2020, 1, 1),
        effective_end_date=None,
        predecessor_id=None,
        known_at_ts_utc=T0,
    )

    async def _run() -> None:
        w_eng = create_async_db_engine(ev_logins.worker_url)
        a_eng = create_async_db_engine(ev_logins.api_url)
        w_sf = create_session_factory(w_eng)
        a_sf = create_session_factory(a_eng)
        try:
            async with AsyncSqlAlchemyUnitOfWork(w_sf) as uow:
                await PostgresMarketDataRepository(uow.session).insert_underlying(underlying)
                await uow.commit()

            # Seed 3 append-only revisions of corporate_events (same fiscal_period='2026Q1'):
            # rev1 (T1): event_date=2026-02-05 scheduled (inside Jan-Feb window)
            # rev2 (T2): event_date=2026-03-10 confirmed (moved AFTER Feb window)
            # rev3 (T3): event_date=2026-03-10 cancelled
            raw_eng = create_async_engine(ev_logins.worker_url)
            try:
                async with raw_eng.begin() as conn:
                    for ev_date, status, ts in (
                        (date(2026, 2, 5), "scheduled", T1),
                        (date(2026, 3, 10), "confirmed", T2),
                        (date(2026, 3, 10), "cancelled", T3),
                    ):
                        await conn.execute(
                            text(
                                "INSERT INTO shared.corporate_events "
                                "(event_id, underlying_id, market_code, event_type, "
                                "fiscal_period, event_date, status, timing, known_at_ts_utc) "
                                "VALUES (:id, :uid, 'us', 'earnings', '2026Q1', "
                                ":d, :st, 'AMC', :ts)"
                            ),
                            {"id": uuid4(), "uid": uid, "d": ev_date, "st": status, "ts": ts},
                        )

                    # Seed 3 revisions of dividends (same declaration_id='regular:2026Q1'):
                    # rev1 (T1): ex_date=2026-02-10 declared 0.25
                    # rev2 (T2): ex_date=2026-03-15 declared 0.30 (shifted out of Feb window)
                    # rev3 (T3): ex_date=2026-03-15 cancelled 0.00
                    for ex_date, status, amt, ts in (
                        (date(2026, 2, 10), "declared", Decimal("0.25"), T1),
                        (date(2026, 3, 15), "declared", Decimal("0.30"), T2),
                        (date(2026, 3, 15), "cancelled", Decimal("0.00"), T3),
                    ):
                        await conn.execute(
                            text(
                                "INSERT INTO shared.dividends "
                                "(dividend_id, underlying_id, market_code, declaration_id, "
                                "ex_date, dividend_type, status, amount, currency, "
                                "known_at_ts_utc) "
                                "VALUES (:id, :uid, 'us', 'regular:2026Q1', :d, 'regular', "
                                ":st, :amt, 'USD', :ts)"
                            ),
                            {
                                "id": uuid4(),
                                "uid": uid,
                                "d": ex_date,
                                "st": status,
                                "amt": amt,
                                "ts": ts,
                            },
                        )
            finally:
                await raw_eng.dispose()

            feb_start, feb_end = date(2026, 1, 1), date(2026, 2, 28)
            q1_start, q1_end = date(2026, 1, 1), date(2026, 3, 31)

            async with AsyncSqlAlchemyUnitOfWork(a_sf) as uow:
                repo = PostgresMarketDataRepository(uow.session)

                # Before T1: empty.
                assert await repo.get_corporate_events_as_of(uid, q1_start, q1_end, T0) == ()
                assert await repo.get_dividends_as_of(uid, q1_start, q1_end, T0) == ()

                # At T1: rev1 visible inside Feb window.
                ev_t1 = await repo.get_corporate_events_as_of(uid, feb_start, feb_end, T1)
                assert len(ev_t1) == 1
                assert ev_t1[0].event_date == date(2026, 2, 5)
                assert ev_t1[0].status is EventStatus.SCHEDULED
                assert ev_t1[0].event_type is CorporateEventType.EARNINGS
                assert ev_t1[0].timing is EventTiming.AMC

                div_t1 = await repo.get_dividends_as_of(uid, feb_start, feb_end, T1)
                assert len(div_t1) == 1
                assert div_t1[0].ex_date == date(2026, 2, 10)
                assert div_t1[0].status is DividendStatus.DECLARED
                assert div_t1[0].dividend_type is DividendType.REGULAR
                assert div_t1[0].amount == Decimal("0.250000")

                # At T2: moved to March -> MUST NOT resurrect stale rev1 inside Feb window!
                assert await repo.get_corporate_events_as_of(uid, feb_start, feb_end, T2) == ()
                ev_t2 = await repo.get_corporate_events_as_of(uid, q1_start, q1_end, T2)
                assert len(ev_t2) == 1
                assert ev_t2[0].event_date == date(2026, 3, 10)
                assert ev_t2[0].status is EventStatus.CONFIRMED

                assert await repo.get_dividends_as_of(uid, feb_start, feb_end, T2) == ()
                div_t2 = await repo.get_dividends_as_of(uid, q1_start, q1_end, T2)
                assert len(div_t2) == 1
                assert div_t2[0].ex_date == date(2026, 3, 15)
                assert div_t2[0].amount == Decimal("0.300000")

                # At T3: latest revision is cancelled.
                ev_t3 = await repo.get_corporate_events_as_of(uid, q1_start, q1_end, T3)
                assert len(ev_t3) == 1 and ev_t3[0].status is EventStatus.CANCELLED
                div_t3 = await repo.get_dividends_as_of(uid, q1_start, q1_end, T3)
                assert len(div_t3) == 1 and div_t3[0].status is DividendStatus.CANCELLED
        finally:
            await w_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())
