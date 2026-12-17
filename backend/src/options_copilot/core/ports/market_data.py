"""MarketDataAdapter port interface (REQ-008, design.md §4)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from typing import Protocol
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


class MarketDataAdapter(Protocol):
    @property
    def market_code(self) -> str: ...

    async def resolve_underlying(
        self, market_code: str, ticker: str, as_of_date: date, cutoff: datetime
    ) -> Underlying: ...

    async def get_latest_chain(self, underlying_ticker: str) -> Sequence[ChainSnapshot]: ...

    async def get_history(
        self, underlying_id: UUID, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]: ...

    async def get_underlying_history(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[UnderlyingBar]: ...

    async def get_calendar(
        self, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[date]: ...

    async def get_risk_free_curve(
        self, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]: ...

    async def get_corporate_events(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]: ...

    async def get_corporate_actions(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]: ...

    async def get_dividends(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]: ...
