"""In-memory fixture sub-clients for UsMarketDataAdapter (ADR-008 pending, NG-05)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from options_copilot.core.canonical.enums import (
    CorporateActionStatus,
    CorporateActionType,
    CorporateEventType,
    DayCountConvention,
    DividendStatus,
    DividendType,
    EventStatus,
    EventTiming,
    InstrumentClass,
    IvStatus,
    UnderlyingStatus,
)
from options_copilot.core.canonical.models import (
    ChainSnapshot,
    CorporateAction,
    CorporateEvent,
    Dividend,
    RiskFreeRatePoint,
    Underlying,
    UnderlyingBar,
)

SAMPLE_AAPL_ID = UUID("00000000-0000-0000-0000-000000000001")
_SAMPLE_AS_OF = date(2025, 1, 15)
_REV1_KNOWN = datetime(2025, 1, 15, 21, 0, tzinfo=UTC)
_REV2_KNOWN = datetime(2025, 1, 16, 12, 0, tzinfo=UTC)
_VENDOR_SYMBOL = "O:AAPL250221C00230000"


def _make_snapshot(snap_id: str, close: str, known_at: datetime) -> ChainSnapshot:
    return ChainSnapshot(
        snapshot_id=UUID(snap_id),
        contract_id=_VENDOR_SYMBOL,
        underlying_id=SAMPLE_AAPL_ID,
        market_code="us",
        as_of_date=_SAMPLE_AS_OF,
        as_of_ts_utc=_REV1_KNOWN,
        known_at_ts_utc=known_at,
        bid=Decimal("4.90"),
        ask=Decimal("5.10"),
        last=Decimal(close),
        close=Decimal(close),
        mark=Decimal(close),
        volume=150,
        open_interest=900,
        underlying_price=Decimal("228.50"),
        iv=Decimal("0.280000"),
        iv_status=IvStatus.VALID,
        delta=Decimal("0.450000"),
        gamma=Decimal("0.02100000"),
        theta=Decimal("-0.070000"),
        vega=Decimal("0.210000"),
        rho=Decimal("0.050000"),
        pricing_model_version=None,
        data_source="us-fixture",
        delay_minutes=15,
        market_data_hash="sha256:fixture",
    )


class FixtureUsPrimaryClient:
    async def fetch_latest_chain(self, underlying_ticker: str) -> Sequence[ChainSnapshot]:
        if underlying_ticker != "AAPL":
            return ()
        return (_make_snapshot("00000000-0000-0000-0000-000000000101", "5.00", _REV1_KNOWN),)


class FixtureUsHistoricalClient:
    async def fetch_underlyings(
        self, ticker: str, as_of_date: date, cutoff: datetime
    ) -> Sequence[Underlying]:
        if ticker != "AAPL":
            return ()
        return (
            Underlying(
                underlying_id=SAMPLE_AAPL_ID,
                market_code="us",
                ticker="AAPL",
                instrument_class=InstrumentClass.EQUITY,
                currency="USD",
                status=UnderlyingStatus.ACTIVE,
                effective_start_date=date(1980, 12, 12),
                effective_end_date=None,
                predecessor_id=None,
                known_at_ts_utc=_REV1_KNOWN,
            ),
        )

    async def fetch_chain_history(
        self, underlying_id: UUID, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]:
        if underlying_id != SAMPLE_AAPL_ID or as_of_date != _SAMPLE_AS_OF:
            return ()
        return (
            _make_snapshot("00000000-0000-0000-0000-000000000201", "5.00", _REV1_KNOWN),
            _make_snapshot("00000000-0000-0000-0000-000000000202", "5.10", _REV2_KNOWN),
        )

    async def fetch_underlying_history(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[UnderlyingBar]:
        if underlying_id != SAMPLE_AAPL_ID or not (start_date <= _SAMPLE_AS_OF <= end_date):
            return ()
        return (
            UnderlyingBar(
                underlying_id=SAMPLE_AAPL_ID,
                market_code="us",
                as_of_date=_SAMPLE_AS_OF,
                open=Decimal("227.00"),
                high=Decimal("229.50"),
                low=Decimal("226.25"),
                close=Decimal("228.50"),
                volume=42_000_000,
                known_at_ts_utc=_REV1_KNOWN,
                data_source="us-fixture",
            ),
        )

    async def fetch_calendar(
        self, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[date]:
        if start_date <= _SAMPLE_AS_OF <= end_date and cutoff >= _REV1_KNOWN:
            return (_SAMPLE_AS_OF,)
        return ()

    async def fetch_risk_free_curve(
        self, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]:
        if as_of_date != _SAMPLE_AS_OF:
            return ()
        return (
            RiskFreeRatePoint(
                curve_point_id=UUID("00000000-0000-0000-0000-000000000301"),
                market_code="us",
                as_of_date=_SAMPLE_AS_OF,
                tenor="3M",
                rate=Decimal("0.043200"),
                source="us-treasury-fixture",
                day_count_convention=DayCountConvention.ACT_365F,
                known_at_ts_utc=_REV1_KNOWN,
            ),
        )


class FixtureUsCorporateEventsClient:
    async def fetch_corporate_events(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]:
        if underlying_id != SAMPLE_AAPL_ID:
            return ()
        return (
            CorporateEvent(
                event_id=UUID("00000000-0000-0000-0000-000000000401"),
                underlying_id=SAMPLE_AAPL_ID,
                market_code="us",
                event_type=CorporateEventType.EARNINGS,
                fiscal_period="2025Q1",
                event_date=date(2025, 1, 30),
                status=EventStatus.CONFIRMED,
                timing=EventTiming.AMC,
                details={},
                known_at_ts_utc=_REV1_KNOWN,
            ),
        )

    async def fetch_corporate_actions(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]:
        if underlying_id != SAMPLE_AAPL_ID:
            return ()
        return (
            CorporateAction(
                action_id=UUID("00000000-0000-0000-0000-000000000501"),
                underlying_id=SAMPLE_AAPL_ID,
                market_code="us",
                corporate_action_key="vendor:fixture:aapl-split-2025-02-10",
                action_type=CorporateActionType.SPLIT,
                effective_date=date(2025, 2, 10),
                ratio_numerator=Decimal("2"),
                ratio_denominator=Decimal("1"),
                status=CorporateActionStatus.CONFIRMED,
                details={},
                known_at_ts_utc=_REV1_KNOWN,
            ),
        )

    async def fetch_dividends(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]:
        if underlying_id != SAMPLE_AAPL_ID:
            return ()
        return (
            Dividend(
                dividend_id=UUID("00000000-0000-0000-0000-000000000601"),
                underlying_id=SAMPLE_AAPL_ID,
                market_code="us",
                declaration_id="regular:2025Q1",
                ex_date=date(2025, 2, 14),
                dividend_type=DividendType.REGULAR,
                status=DividendStatus.DECLARED,
                pay_date=date(2025, 2, 20),
                amount=Decimal("0.250000"),
                currency="USD",
                known_at_ts_utc=_REV1_KNOWN,
            ),
        )
