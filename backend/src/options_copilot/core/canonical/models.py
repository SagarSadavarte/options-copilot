"""Immutable, framework- and market-agnostic canonical domain models (REQ-007)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from types import MappingProxyType
from uuid import UUID

from options_copilot.core.canonical.enums import (
    ContractStatus,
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
    OutboxStatus,
    SettlementTiming,
    SettlementType,
    UnderlyingStatus,
)

_EMPTY_MAPPING: Mapping[str, object] = MappingProxyType({})


def _require_tz_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValueError(f"Field '{field_name}' must be a timezone-aware datetime.")


@dataclass(frozen=True, slots=True)
class Underlying:
    underlying_id: UUID
    market_code: str
    ticker: str
    instrument_class: InstrumentClass
    currency: str
    status: UnderlyingStatus
    effective_start_date: date
    effective_end_date: date | None
    predecessor_id: UUID | None
    known_at_ts_utc: datetime

    def __post_init__(self) -> None:
        _require_tz_aware(self.known_at_ts_utc, "known_at_ts_utc")


@dataclass(frozen=True, slots=True)
class UnderlyingBar:
    underlying_id: UUID
    market_code: str
    as_of_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    known_at_ts_utc: datetime
    data_source: str

    def __post_init__(self) -> None:
        _require_tz_aware(self.known_at_ts_utc, "known_at_ts_utc")


@dataclass(frozen=True, slots=True)
class OptionContract:
    contract_id: str
    underlying_id: UUID
    market_code: str
    option_type: OptionType
    strike: Decimal
    expiry_date: date
    exercise_style: ExerciseStyle
    settlement_type: SettlementType
    settlement_timing: SettlementTiming
    multiplier: Decimal
    status: ContractStatus
    is_standard: bool
    known_at_ts_utc: datetime

    def __post_init__(self) -> None:
        _require_tz_aware(self.known_at_ts_utc, "known_at_ts_utc")


@dataclass(frozen=True, slots=True)
class ChainSnapshot:
    snapshot_id: UUID
    contract_id: str
    underlying_id: UUID
    market_code: str
    as_of_date: date
    as_of_ts_utc: datetime
    known_at_ts_utc: datetime
    bid: Decimal | None
    ask: Decimal | None
    last: Decimal | None
    close: Decimal | None
    mark: Decimal | None
    volume: int | None
    open_interest: int | None
    underlying_price: Decimal
    iv: Decimal | None
    iv_status: IvStatus
    delta: Decimal | None
    gamma: Decimal | None
    theta: Decimal | None
    vega: Decimal | None
    rho: Decimal | None
    pricing_model_version: str | None
    data_source: str
    delay_minutes: int
    market_data_hash: str

    def __post_init__(self) -> None:
        _require_tz_aware(self.as_of_ts_utc, "as_of_ts_utc")
        _require_tz_aware(self.known_at_ts_utc, "known_at_ts_utc")


@dataclass(frozen=True, slots=True)
class CorporateAction:
    action_id: UUID
    underlying_id: UUID
    market_code: str
    action_type: str
    effective_date: date
    ratio_numerator: Decimal | None
    ratio_denominator: Decimal | None
    details: Mapping[str, object]
    known_at_ts_utc: datetime

    def __post_init__(self) -> None:
        _require_tz_aware(self.known_at_ts_utc, "known_at_ts_utc")


@dataclass(frozen=True, slots=True)
class CorporateEvent:
    event_id: UUID
    underlying_id: UUID
    market_code: str
    event_type: CorporateEventType
    fiscal_period: str
    event_date: date
    status: EventStatus
    timing: EventTiming | None
    details: Mapping[str, object]
    known_at_ts_utc: datetime

    def __post_init__(self) -> None:
        _require_tz_aware(self.known_at_ts_utc, "known_at_ts_utc")


@dataclass(frozen=True, slots=True)
class Dividend:
    dividend_id: UUID
    underlying_id: UUID
    market_code: str
    declaration_id: str
    ex_date: date
    dividend_type: DividendType
    status: DividendStatus
    pay_date: date | None
    amount: Decimal
    currency: str
    known_at_ts_utc: datetime

    def __post_init__(self) -> None:
        _require_tz_aware(self.known_at_ts_utc, "known_at_ts_utc")


@dataclass(frozen=True, slots=True)
class RiskFreeRatePoint:
    curve_point_id: UUID
    market_code: str
    as_of_date: date
    tenor: str
    rate: Decimal
    source: str
    day_count_convention: DayCountConvention
    known_at_ts_utc: datetime

    def __post_init__(self) -> None:
        _require_tz_aware(self.known_at_ts_utc, "known_at_ts_utc")


@dataclass(frozen=True, slots=True)
class OutboxEvent:
    event_id: UUID
    tenant_id: UUID | None
    aggregate_type: str
    aggregate_id: str
    event_type: str
    event_version: int
    payload: Mapping[str, object]
    headers: Mapping[str, object]
    occurred_at_utc: datetime
    status: OutboxStatus
    attempts: int
    next_attempt_at_utc: datetime
    published_at_utc: datetime | None
    last_error: str | None

    def __post_init__(self) -> None:
        _require_tz_aware(self.occurred_at_utc, "occurred_at_utc")
        _require_tz_aware(self.next_attempt_at_utc, "next_attempt_at_utc")
        if self.published_at_utc is not None:
            _require_tz_aware(self.published_at_utc, "published_at_utc")


@dataclass(frozen=True, slots=True)
class AuditEntry:
    audit_id: UUID
    timestamp_utc: datetime
    category: str
    tenant_id: UUID | None = None
    user_sub: str | None = None
    correlation_id: str | None = None
    market_code: str | None = None
    profile_version: str | None = None
    feature_version: str | None = None
    agent_name: str | None = None
    provider: str | None = None
    model_id: str | None = None
    model_version: str | None = None
    provider_request_id: str | None = None
    prompt_template_id: str | None = None
    prompt_version: str | None = None
    prompt_hash: str | None = None
    rubric_version: str | None = None
    deterministic_input_ref: str | None = None
    output_hash: str | None = None
    verdict: str | None = None
    triggered_rules: Sequence[str] | None = None
    usage_tokens: Mapping[str, object] | None = None
    latency_ms: int | None = None
    status: str | None = None
    details: Mapping[str, object] = field(default_factory=lambda: _EMPTY_MAPPING)

    def __post_init__(self) -> None:
        _require_tz_aware(self.timestamp_utc, "timestamp_utc")
