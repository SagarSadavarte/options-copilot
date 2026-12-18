"""Integration tests for AsyncSqlAlchemyUnitOfWork and chain_snapshots PIT reads (AC-008)."""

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
    ContractStatus,
    CorporateActionStatus,
    CorporateActionType,
    DayCountConvention,
    ExerciseStyle,
    InstrumentClass,
    IvStatus,
    OptionType,
    SettlementTiming,
    SettlementType,
    UnderlyingStatus,
)
from options_copilot.core.canonical.models import (
    ChainSnapshot,
    CorporateAction,
    OptionContract,
    RiskFreeRatePoint,
    Underlying,
)
from options_copilot.core.ports.persistence import MarketDataRepository
from tests.integration.conftest import MemberLogins, run_alembic

AS_OF = date(2025, 1, 15)
REV1_TS = datetime(2025, 1, 15, 21, 0, tzinfo=UTC)
REV2_TS = datetime(2025, 1, 16, 12, 0, tzinfo=UTC)
CUTOFF_BEFORE = datetime(2025, 1, 15, 20, 0, tzinfo=UTC)
CUTOFF_MID = datetime(2025, 1, 15, 22, 0, tzinfo=UTC)
CUTOFF_AFTER = datetime(2025, 1, 16, 15, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def repo_logins(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> MemberLogins:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)

    async def _ensure_part() -> None:
        eng = create_async_engine(logins.worker_url)
        try:
            async with eng.begin() as conn:
                await conn.execute(
                    text("SELECT system.ensure_monthly_partitions(:d, 0)"),
                    {"d": AS_OF},
                )
        finally:
            await eng.dispose()

    asyncio.run(_ensure_part())
    return logins


def test_chain_snapshots_distinct_on_as_of_read_and_ping(repo_logins: MemberLogins) -> None:
    """AC-008: DISTINCT ON returns only latest revision with known_at_ts_utc <= cutoff."""
    uid = uuid4()
    cid = f"O_AAPL_{uuid4().hex[:6]}"
    mkt = "us"

    underlying = Underlying(
        underlying_id=uid,
        market_code=mkt,
        ticker=f"A{uuid4().hex[:4].upper()}",
        instrument_class=InstrumentClass.EQUITY,
        currency="USD",
        status=UnderlyingStatus.ACTIVE,
        effective_start_date=date(2020, 1, 1),
        effective_end_date=None,
        predecessor_id=None,
        known_at_ts_utc=CUTOFF_BEFORE,
    )
    contract = OptionContract(
        contract_id=cid,
        underlying_id=uid,
        market_code=mkt,
        option_type=OptionType.CALL,
        strike=Decimal("200.0000"),
        expiry_date=date(2025, 2, 21),
        exercise_style=ExerciseStyle.AMERICAN,
        settlement_type=SettlementType.PHYSICAL,
        settlement_timing=SettlementTiming.PM,
        multiplier=Decimal("100.0000"),
        status=ContractStatus.ACTIVE,
        is_standard=True,
        known_at_ts_utc=CUTOFF_BEFORE,
    )
    rev1 = ChainSnapshot(
        snapshot_id=uuid4(),
        contract_id=cid,
        underlying_id=uid,
        market_code=mkt,
        as_of_date=AS_OF,
        as_of_ts_utc=REV1_TS,
        known_at_ts_utc=REV1_TS,
        bid=Decimal("4.90"),
        ask=Decimal("5.10"),
        last=Decimal("5.00"),
        close=Decimal("5.00"),
        mark=Decimal("5.00"),
        volume=100,
        open_interest=500,
        underlying_price=Decimal("201.00"),
        iv=Decimal("0.300000"),
        iv_status=IvStatus.VALID,
        delta=Decimal("0.500000"),
        gamma=Decimal("0.02000000"),
        theta=Decimal("-0.050000"),
        vega=Decimal("0.150000"),
        rho=Decimal("0.030000"),
        pricing_model_version=None,
        data_source="fixture",
        delay_minutes=15,
        market_data_hash="h1",
    )
    rev2 = ChainSnapshot(
        snapshot_id=uuid4(),
        contract_id=cid,
        underlying_id=uid,
        market_code=mkt,
        as_of_date=AS_OF,
        as_of_ts_utc=REV1_TS,
        known_at_ts_utc=REV2_TS,
        bid=Decimal("5.00"),
        ask=Decimal("5.20"),
        last=Decimal("5.10"),
        close=Decimal("5.10"),
        mark=Decimal("5.10"),
        volume=120,
        open_interest=510,
        underlying_price=Decimal("201.00"),
        iv=Decimal("0.310000"),
        iv_status=IvStatus.VALID,
        delta=Decimal("0.510000"),
        gamma=Decimal("0.02000000"),
        theta=Decimal("-0.050000"),
        vega=Decimal("0.150000"),
        rho=Decimal("0.030000"),
        pricing_model_version=None,
        data_source="fixture",
        delay_minutes=15,
        market_data_hash="h2",
    )

    async def _run() -> None:
        w_eng = create_async_db_engine(repo_logins.worker_url)
        a_eng = create_async_db_engine(repo_logins.api_url)
        w_sf = create_session_factory(w_eng)
        a_sf = create_session_factory(a_eng)
        try:
            # Write as svc_worker_login inside UoW.
            async with AsyncSqlAlchemyUnitOfWork(w_sf) as uow:
                repo: MarketDataRepository = PostgresMarketDataRepository(uow.session)
                await repo.insert_underlying(underlying)
                await repo.insert_contract(contract)
                await repo.append_chain_snapshots([rev1, rev2])
                await uow.commit()

            # Read as svc_api_login (least privilege).
            async with AsyncSqlAlchemyUnitOfWork(a_sf) as uow:
                api_repo = PostgresMarketDataRepository(uow.session)
                assert await api_repo.ping() is True

                before = [
                    s
                    for s in await api_repo.get_chain_snapshots_as_of(mkt, AS_OF, CUTOFF_BEFORE)
                    if s.contract_id == cid
                ]
                assert before == []

                mid = [
                    s
                    for s in await api_repo.get_chain_snapshots_as_of(mkt, AS_OF, CUTOFF_MID)
                    if s.contract_id == cid
                ]
                assert len(mid) == 1
                assert mid[0].close == Decimal("5.00")
                assert mid[0].snapshot_id == rev1.snapshot_id

                after = [
                    s
                    for s in await api_repo.get_chain_snapshots_as_of(mkt, AS_OF, CUTOFF_AFTER)
                    if s.contract_id == cid
                ]
                assert len(after) == 1
                assert after[0].close == Decimal("5.10")
                assert after[0].snapshot_id == rev2.snapshot_id

            # Corporate actions & risk-free curve append/read-as-of round-trip.
            ca = CorporateAction(
                action_id=uuid4(),
                underlying_id=uid,
                market_code=mkt,
                corporate_action_key="canonical:split:2026-06-15",
                action_type=CorporateActionType.SPLIT,
                effective_date=AS_OF,
                ratio_numerator=Decimal("2"),
                ratio_denominator=Decimal("1"),
                status=CorporateActionStatus.ANNOUNCED,
                details={"note": "2-for-1"},
                known_at_ts_utc=REV1_TS,
            )
            rf = RiskFreeRatePoint(
                curve_point_id=uuid4(),
                market_code=mkt,
                as_of_date=AS_OF,
                tenor=f"3M_{uuid4().hex[:4]}",
                rate=Decimal("0.045000"),
                source="treasury",
                day_count_convention=DayCountConvention.ACT_365F,
                known_at_ts_utc=REV1_TS,
            )
            async with AsyncSqlAlchemyUnitOfWork(w_sf) as uow:
                w_repo = PostgresMarketDataRepository(uow.session)
                await w_repo.append_corporate_actions([ca])
                await w_repo.append_risk_free_curve([rf])
                await uow.commit()

            async with AsyncSqlAlchemyUnitOfWork(a_sf) as uow:
                a_repo = PostgresMarketDataRepository(uow.session)
                assert (
                    await a_repo.get_corporate_actions_as_of(uid, AS_OF, AS_OF, CUTOFF_BEFORE) == ()
                )
                got_ca = await a_repo.get_corporate_actions_as_of(uid, AS_OF, AS_OF, CUTOFF_MID)
                assert len(got_ca) == 1 and got_ca[0].action_type is CorporateActionType.SPLIT
                got_rf = [
                    p
                    for p in await a_repo.get_risk_free_curve_as_of(mkt, AS_OF, CUTOFF_MID)
                    if p.tenor == rf.tenor
                ]
                assert len(got_rf) == 1 and got_rf[0].rate == Decimal("0.045000")
        finally:
            await w_eng.dispose()
            await a_eng.dispose()

    asyncio.run(_run())
