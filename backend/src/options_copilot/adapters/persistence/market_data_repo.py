"""PostgreSQL point-in-time MarketDataRepository using DISTINCT ON (REQ-011, AC-008)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from options_copilot.adapters.persistence.tables import (
    chain_snapshots_table,
    corporate_actions_table,
    corporate_events_table,
    dividends_table,
    option_contracts_lifecycle_history_table,
    option_contracts_table,
    risk_free_curves_table,
    underlyings_lifecycle_history_table,
    underlyings_table,
)
from options_copilot.core.canonical.enums import (
    ContractStatus,
    CorporateActionStatus,
    CorporateActionType,
    CorporateEventType,
    DayCountConvention,
    DividendStatus,
    DividendType,
    EventStatus,
    EventTiming,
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
    CorporateEvent,
    Dividend,
    OptionContract,
    RiskFreeRatePoint,
    Underlying,
)


def to_jsonable(value: object) -> Any:
    """Convert frozen canonical containers (MappingProxyType, tuple, frozenset) to JSONable."""
    if isinstance(value, Mapping):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, frozenset, set)):
        return [to_jsonable(v) for v in value]
    return value


def _validate_cutoff(cutoff: datetime) -> datetime:
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("cutoff must be timezone-aware")
    return cutoff.astimezone(UTC)


def _validate_date_range(start_date: date, end_date: date) -> None:
    if start_date > end_date:
        raise ValueError("start_date must be <= end_date")


class PostgresMarketDataRepository:
    """Async PostgreSQL implementation of core.ports.persistence.MarketDataRepository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def insert_underlying(self, underlying: Underlying) -> None:
        stmt = insert(underlyings_table).values(
            underlying_id=underlying.underlying_id,
            market_code=underlying.market_code,
            ticker=underlying.ticker,
            instrument_class=underlying.instrument_class.value,
            currency=underlying.currency,
            status=underlying.status.value,
            effective_start_date=underlying.effective_start_date,
            effective_end_date=underlying.effective_end_date,
            predecessor_id=underlying.predecessor_id,
            known_at_ts_utc=underlying.known_at_ts_utc,
        )
        await self._session.execute(stmt)

    async def get_underlying_as_of(
        self, underlying_id: UUID, cutoff: datetime
    ) -> Underlying | None:
        """Reconstruct Underlying lifecycle state at ``cutoff`` without look-ahead (F4)."""
        cutoff_utc = _validate_cutoff(cutoff)
        u = underlyings_table
        base = (
            (await self._session.execute(select(u).where(u.c.underlying_id == underlying_id)))
            .mappings()
            .one_or_none()
        )
        if base is None:
            return None

        h = underlyings_lifecycle_history_table
        hist = (
            (
                await self._session.execute(
                    select(h)
                    .where(
                        h.c.underlying_id == underlying_id,
                        h.c.new_known_at_ts_utc > cutoff_utc,
                    )
                    .order_by(h.c.new_known_at_ts_utc.asc())
                    .limit(1)
                )
            )
            .mappings()
            .one_or_none()
        )
        if hist is not None:
            old_known = hist["old_known_at_ts_utc"].astimezone(UTC)
            if old_known > cutoff_utc:
                return None
            status = hist["old_status"]
            effective_end = hist["old_effective_end"]
            predecessor_id = hist["old_predecessor_id"]
            known_at = old_known
        else:
            known_at = base["known_at_ts_utc"].astimezone(UTC)
            if known_at > cutoff_utc:
                return None
            status = base["status"]
            effective_end = base["effective_end_date"]
            predecessor_id = base["predecessor_id"]

        return Underlying(
            underlying_id=base["underlying_id"],
            market_code=base["market_code"],
            ticker=base["ticker"],
            instrument_class=InstrumentClass(base["instrument_class"]),
            currency=str(base["currency"]).strip(),
            status=UnderlyingStatus(status),
            effective_start_date=base["effective_start_date"],
            effective_end_date=effective_end,
            predecessor_id=predecessor_id,
            known_at_ts_utc=known_at,
        )

    async def insert_contract(self, contract: OptionContract) -> None:
        stmt = insert(option_contracts_table).values(
            contract_id=contract.contract_id,
            underlying_id=contract.underlying_id,
            market_code=contract.market_code,
            option_type=contract.option_type.value,
            strike=contract.strike,
            expiry_date=contract.expiry_date,
            exercise_style=contract.exercise_style.value,
            settlement_type=contract.settlement_type.value,
            settlement_timing=contract.settlement_timing.value,
            multiplier=contract.multiplier,
            status=contract.status.value,
            is_standard=contract.is_standard,
            known_at_ts_utc=contract.known_at_ts_utc,
        )
        await self._session.execute(stmt)

    async def get_contract_as_of(self, contract_id: str, cutoff: datetime) -> OptionContract | None:
        """Reconstruct OptionContract lifecycle state at ``cutoff`` without look-ahead (F4)."""
        cutoff_utc = _validate_cutoff(cutoff)
        c = option_contracts_table
        base = (
            (await self._session.execute(select(c).where(c.c.contract_id == contract_id)))
            .mappings()
            .one_or_none()
        )
        if base is None:
            return None

        h = option_contracts_lifecycle_history_table
        hist = (
            (
                await self._session.execute(
                    select(h)
                    .where(
                        h.c.contract_id == contract_id,
                        h.c.new_known_at_ts_utc > cutoff_utc,
                    )
                    .order_by(h.c.new_known_at_ts_utc.asc())
                    .limit(1)
                )
            )
            .mappings()
            .one_or_none()
        )
        if hist is not None:
            old_known = hist["old_known_at_ts_utc"].astimezone(UTC)
            if old_known > cutoff_utc:
                return None
            status = hist["old_status"]
            is_standard = hist["old_is_standard"]
            known_at = old_known
        else:
            known_at = base["known_at_ts_utc"].astimezone(UTC)
            if known_at > cutoff_utc:
                return None
            status = base["status"]
            is_standard = base["is_standard"]

        return OptionContract(
            contract_id=base["contract_id"],
            underlying_id=base["underlying_id"],
            market_code=base["market_code"],
            option_type=OptionType(base["option_type"]),
            strike=base["strike"],
            expiry_date=base["expiry_date"],
            exercise_style=ExerciseStyle(base["exercise_style"]),
            settlement_type=SettlementType(base["settlement_type"]),
            settlement_timing=SettlementTiming(base["settlement_timing"]),
            multiplier=base["multiplier"],
            status=ContractStatus(status),
            is_standard=bool(is_standard),
            known_at_ts_utc=known_at,
        )

    async def append_chain_snapshots(self, snapshots: Sequence[ChainSnapshot]) -> None:
        if not snapshots:
            return
        rows = [
            {
                "snapshot_id": s.snapshot_id,
                "contract_id": s.contract_id,
                "underlying_id": s.underlying_id,
                "market_code": s.market_code,
                "as_of_date": s.as_of_date,
                "as_of_ts_utc": s.as_of_ts_utc,
                "known_at_ts_utc": s.known_at_ts_utc,
                "bid": s.bid,
                "ask": s.ask,
                "last": s.last,
                "close": s.close,
                "mark": s.mark,
                "volume": s.volume,
                "open_interest": s.open_interest,
                "underlying_price": s.underlying_price,
                "iv": s.iv,
                "iv_status": s.iv_status.value,
                "delta": s.delta,
                "gamma": s.gamma,
                "theta": s.theta,
                "vega": s.vega,
                "rho": s.rho,
                "pricing_model_version": s.pricing_model_version,
                "data_source": s.data_source,
                "delay_minutes": s.delay_minutes,
                "market_data_hash": s.market_data_hash,
            }
            for s in snapshots
        ]
        await self._session.execute(insert(chain_snapshots_table), rows)

    async def get_chain_snapshots_as_of(
        self, market_code: str, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]:
        cutoff_utc = _validate_cutoff(cutoff)
        t = chain_snapshots_table
        stmt = (
            select(t)
            .distinct(t.c.contract_id, t.c.as_of_date)
            .where(
                t.c.market_code == market_code,
                t.c.as_of_date == as_of_date,
                t.c.as_of_ts_utc <= cutoff_utc,
                t.c.known_at_ts_utc <= cutoff_utc,
            )
            .order_by(t.c.contract_id, t.c.as_of_date, t.c.known_at_ts_utc.desc())
        )
        rows = (await self._session.execute(stmt)).mappings().all()
        return tuple(
            ChainSnapshot(
                snapshot_id=r["snapshot_id"],
                contract_id=r["contract_id"],
                underlying_id=r["underlying_id"],
                market_code=r["market_code"],
                as_of_date=r["as_of_date"],
                as_of_ts_utc=r["as_of_ts_utc"].astimezone(UTC),
                known_at_ts_utc=r["known_at_ts_utc"].astimezone(UTC),
                bid=r["bid"],
                ask=r["ask"],
                last=r["last"],
                close=r["close"],
                mark=r["mark"],
                volume=r["volume"],
                open_interest=r["open_interest"],
                underlying_price=r["underlying_price"],
                iv=r["iv"],
                iv_status=IvStatus(r["iv_status"]),
                delta=r["delta"],
                gamma=r["gamma"],
                theta=r["theta"],
                vega=r["vega"],
                rho=r["rho"],
                pricing_model_version=r["pricing_model_version"],
                data_source=r["data_source"],
                delay_minutes=r["delay_minutes"],
                market_data_hash=r["market_data_hash"],
            )
            for r in rows
        )

    async def get_corporate_events_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]:
        cutoff_utc = _validate_cutoff(cutoff)
        _validate_date_range(start_date, end_date)
        t = corporate_events_table
        # Resolve latest eligible revision per drift-free key BEFORE filtering event_date
        # so an event moved out of the window does not resurrect a stale earlier revision.
        latest = (
            select(t)
            .distinct(t.c.underlying_id, t.c.event_type, t.c.fiscal_period)
            .where(t.c.underlying_id == underlying_id, t.c.known_at_ts_utc <= cutoff_utc)
            .order_by(
                t.c.underlying_id,
                t.c.event_type,
                t.c.fiscal_period,
                t.c.known_at_ts_utc.desc(),
            )
            .subquery()
        )
        stmt = (
            select(latest)
            .where(latest.c.event_date >= start_date, latest.c.event_date <= end_date)
            .order_by(latest.c.event_date, latest.c.event_type, latest.c.fiscal_period)
        )
        rows = (await self._session.execute(stmt)).mappings().all()
        return tuple(
            CorporateEvent(
                event_id=r["event_id"],
                underlying_id=r["underlying_id"],
                market_code=r["market_code"],
                event_type=CorporateEventType(r["event_type"]),
                fiscal_period=r["fiscal_period"],
                event_date=r["event_date"],
                status=EventStatus(r["status"]),
                timing=EventTiming(r["timing"]) if r["timing"] is not None else None,
                details=r["details"],
                known_at_ts_utc=r["known_at_ts_utc"].astimezone(UTC),
            )
            for r in rows
        )

    async def get_dividends_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]:
        cutoff_utc = _validate_cutoff(cutoff)
        _validate_date_range(start_date, end_date)
        t = dividends_table
        latest = (
            select(t)
            .distinct(t.c.underlying_id, t.c.declaration_id)
            .where(t.c.underlying_id == underlying_id, t.c.known_at_ts_utc <= cutoff_utc)
            .order_by(t.c.underlying_id, t.c.declaration_id, t.c.known_at_ts_utc.desc())
            .subquery()
        )
        stmt = (
            select(latest)
            .where(latest.c.ex_date >= start_date, latest.c.ex_date <= end_date)
            .order_by(latest.c.ex_date, latest.c.declaration_id)
        )
        rows = (await self._session.execute(stmt)).mappings().all()
        return tuple(
            Dividend(
                dividend_id=r["dividend_id"],
                underlying_id=r["underlying_id"],
                market_code=r["market_code"],
                declaration_id=r["declaration_id"],
                ex_date=r["ex_date"],
                dividend_type=DividendType(r["dividend_type"]),
                status=DividendStatus(r["status"]),
                pay_date=r["pay_date"],
                amount=r["amount"],
                currency=r["currency"],
                known_at_ts_utc=r["known_at_ts_utc"].astimezone(UTC),
            )
            for r in rows
        )

    async def append_corporate_actions(self, actions: Sequence[CorporateAction]) -> None:
        if not actions:
            return
        rows = [
            {
                "action_id": a.action_id,
                "underlying_id": a.underlying_id,
                "market_code": a.market_code,
                "corporate_action_key": a.corporate_action_key,
                "action_type": a.action_type.value,
                "effective_date": a.effective_date,
                "ratio_numerator": a.ratio_numerator,
                "ratio_denominator": a.ratio_denominator,
                "status": a.status.value,
                "details": to_jsonable(a.details),
                "known_at_ts_utc": a.known_at_ts_utc,
            }
            for a in actions
        ]
        await self._session.execute(insert(corporate_actions_table), rows)

    async def get_corporate_actions_as_of(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]:
        cutoff_utc = _validate_cutoff(cutoff)
        _validate_date_range(start_date, end_date)
        t = corporate_actions_table
        # Resolve latest eligible revision per (underlying_id, corporate_action_key)
        # BEFORE filtering effective_date so postponed actions do not resurrect stale dates.
        latest = (
            select(t)
            .distinct(t.c.underlying_id, t.c.corporate_action_key)
            .where(t.c.underlying_id == underlying_id, t.c.known_at_ts_utc <= cutoff_utc)
            .order_by(
                t.c.underlying_id,
                t.c.corporate_action_key,
                t.c.known_at_ts_utc.desc(),
            )
            .subquery()
        )
        stmt = (
            select(latest)
            .where(latest.c.effective_date >= start_date, latest.c.effective_date <= end_date)
            .order_by(latest.c.effective_date, latest.c.corporate_action_key)
        )
        rows = (await self._session.execute(stmt)).mappings().all()
        return tuple(
            CorporateAction(
                action_id=r["action_id"],
                underlying_id=r["underlying_id"],
                market_code=r["market_code"],
                corporate_action_key=r["corporate_action_key"],
                action_type=CorporateActionType(r["action_type"]),
                effective_date=r["effective_date"],
                ratio_numerator=r["ratio_numerator"],
                ratio_denominator=r["ratio_denominator"],
                status=CorporateActionStatus(r["status"]),
                details=r["details"],
                known_at_ts_utc=r["known_at_ts_utc"].astimezone(UTC),
            )
            for r in rows
        )

    async def append_risk_free_curve(self, points: Sequence[RiskFreeRatePoint]) -> None:
        if not points:
            return
        rows = [
            {
                "curve_point_id": p.curve_point_id,
                "market_code": p.market_code,
                "as_of_date": p.as_of_date,
                "tenor": p.tenor,
                "rate": p.rate,
                "source": p.source,
                "day_count_convention": p.day_count_convention.value,
                "known_at_ts_utc": p.known_at_ts_utc,
            }
            for p in points
        ]
        await self._session.execute(insert(risk_free_curves_table), rows)

    async def get_risk_free_curve_as_of(
        self, market_code: str, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]:
        cutoff_utc = _validate_cutoff(cutoff)
        t = risk_free_curves_table
        stmt = (
            select(t)
            .distinct(t.c.market_code, t.c.as_of_date, t.c.tenor, t.c.source)
            .where(
                t.c.market_code == market_code,
                t.c.as_of_date == as_of_date,
                t.c.known_at_ts_utc <= cutoff_utc,
            )
            .order_by(
                t.c.market_code,
                t.c.as_of_date,
                t.c.tenor,
                t.c.source,
                t.c.known_at_ts_utc.desc(),
            )
        )
        rows = (await self._session.execute(stmt)).mappings().all()
        return tuple(
            RiskFreeRatePoint(
                curve_point_id=r["curve_point_id"],
                market_code=r["market_code"],
                as_of_date=r["as_of_date"],
                tenor=r["tenor"],
                rate=r["rate"],
                source=r["source"],
                day_count_convention=DayCountConvention(r["day_count_convention"]),
                known_at_ts_utc=r["known_at_ts_utc"].astimezone(UTC),
            )
            for r in rows
        )

    async def ping(self) -> bool:
        val = await self._session.scalar(text("SELECT 1"))
        return val == 1
