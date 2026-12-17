"""US split-vendor MarketDataAdapter facade (ADR-003, REQ-009)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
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


def _normalize_contract_id(raw_symbol: str) -> str:
    """Strip vendor prefixes (e.g. Massive 'O:') to return canonical OCC symbol."""
    return raw_symbol[2:] if raw_symbol.startswith("O:") else raw_symbol


def _normalize_snapshot(snapshot: ChainSnapshot) -> ChainSnapshot:
    cleaned = _normalize_contract_id(snapshot.contract_id)
    if cleaned == snapshot.contract_id:
        return snapshot
    return replace(snapshot, contract_id=cleaned)


class UsPrimaryQuotesClient(Protocol):
    async def fetch_latest_chain(self, underlying_ticker: str) -> Sequence[ChainSnapshot]: ...


class UsHistoricalBackfillClient(Protocol):
    async def fetch_underlyings(
        self, ticker: str, as_of_date: date, cutoff: datetime
    ) -> Sequence[Underlying]: ...

    async def fetch_chain_history(
        self, underlying_id: UUID, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]: ...

    async def fetch_underlying_history(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[UnderlyingBar]: ...

    async def fetch_calendar(
        self, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[date]: ...

    async def fetch_risk_free_curve(
        self, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]: ...


class UsCorporateEventsClient(Protocol):
    async def fetch_corporate_events(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]: ...

    async def fetch_corporate_actions(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]: ...

    async def fetch_dividends(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]: ...


class UsMarketDataAdapter:
    """Facade delegating US market data reads to injected vendor sub-clients (ADR-003)."""

    def __init__(
        self,
        *,
        primary_client: UsPrimaryQuotesClient,
        historical_client: UsHistoricalBackfillClient,
        corporate_events_client: UsCorporateEventsClient,
    ) -> None:
        self._primary = primary_client
        self._historical = historical_client
        self._events = corporate_events_client

    @property
    def market_code(self) -> str:
        return "us"

    async def resolve_underlying(
        self, market_code: str, ticker: str, as_of_date: date, cutoff: datetime
    ) -> Underlying:
        if market_code != self.market_code:
            raise LookupError(f"Unsupported market_code {market_code!r} for US adapter.")
        candidates = await self._historical.fetch_underlyings(ticker, as_of_date, cutoff)
        eligible = [
            u
            for u in candidates
            if u.known_at_ts_utc <= cutoff
            and u.effective_start_date <= as_of_date
            and (u.effective_end_date is None or u.effective_end_date >= as_of_date)
        ]
        if not eligible:
            raise LookupError(
                f"No underlying found for ticker {ticker!r} as of {as_of_date} (cutoff {cutoff})."
            )
        return max(eligible, key=lambda u: (u.known_at_ts_utc, u.effective_start_date))

    async def get_latest_chain(self, underlying_ticker: str) -> Sequence[ChainSnapshot]:
        raw = await self._primary.fetch_latest_chain(underlying_ticker)
        return tuple(_normalize_snapshot(s) for s in raw)

    async def get_history(
        self, underlying_id: UUID, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]:
        raw = await self._historical.fetch_chain_history(underlying_id, as_of_date, cutoff)
        return tuple(_normalize_snapshot(s) for s in raw if s.known_at_ts_utc <= cutoff)

    async def get_underlying_history(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[UnderlyingBar]:
        raw = await self._historical.fetch_underlying_history(
            underlying_id, start_date, end_date, cutoff
        )
        return tuple(b for b in raw if b.known_at_ts_utc <= cutoff)

    async def get_calendar(
        self, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[date]:
        return tuple(await self._historical.fetch_calendar(start_date, end_date, cutoff))

    async def get_risk_free_curve(
        self, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]:
        raw = await self._historical.fetch_risk_free_curve(as_of_date, cutoff)
        return tuple(p for p in raw if p.known_at_ts_utc <= cutoff)

    async def get_corporate_events(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]:
        raw = await self._events.fetch_corporate_events(underlying_id, start_date, end_date, cutoff)
        return tuple(e for e in raw if e.known_at_ts_utc <= cutoff)

    async def get_corporate_actions(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]:
        raw = await self._events.fetch_corporate_actions(
            underlying_id, start_date, end_date, cutoff
        )
        return tuple(a for a in raw if a.known_at_ts_utc <= cutoff)

    async def get_dividends(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]:
        raw = await self._events.fetch_dividends(underlying_id, start_date, end_date, cutoff)
        return tuple(d for d in raw if d.known_at_ts_utc <= cutoff)
