"""Disabled India (in) MarketDataAdapter stub (REQ-001, REQ-009)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID

from options_copilot.core.canonical.models import (
    ChainSnapshot,
    CorporateAction,
    CorporateEvent,
    Dividend,
    RiskFreeRatePoint,
    Underlying,
    UnderlyingBar,
)

_MSG = "India (in) market data adapter is not implemented yet."


class IndiaMarketDataAdapter:
    @property
    def market_code(self) -> str:
        return "in"

    async def resolve_underlying(
        self, market_code: str, ticker: str, as_of_date: date, cutoff: datetime
    ) -> Underlying:
        raise NotImplementedError(_MSG)

    async def get_latest_chain(self, underlying_ticker: str) -> Sequence[ChainSnapshot]:
        raise NotImplementedError(_MSG)

    async def get_history(
        self, underlying_id: UUID, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]:
        raise NotImplementedError(_MSG)

    async def get_underlying_history(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[UnderlyingBar]:
        raise NotImplementedError(_MSG)

    async def get_calendar(
        self, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[date]:
        raise NotImplementedError(_MSG)

    async def get_risk_free_curve(
        self, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]:
        raise NotImplementedError(_MSG)

    async def get_corporate_events(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]:
        raise NotImplementedError(_MSG)

    async def get_corporate_actions(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]:
        raise NotImplementedError(_MSG)

    async def get_dividends(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]:
        raise NotImplementedError(_MSG)
