"""Immutable, framework- and market-agnostic canonical domain models (REQ-007)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import MappingProxyType
from uuid import UUID

from options_copilot.core.canonical.enums import (
    AuditCategory,
    ContractStatus,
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
    OutboxStatus,
    SettlementTiming,
    SettlementType,
    UnderlyingStatus,
)

_EMPTY_MAPPING: Mapping[str, object] = MappingProxyType({})
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_MARKET_CODE_RE = re.compile(r"^[a-z]{2,4}$")
_ZERO_OFFSET = timedelta(0)


def _require_utc(value: datetime, field_name: str) -> None:
    offset = value.utcoffset()
    if value.tzinfo is None or offset is None:
        raise ValueError(f"Field '{field_name}' must be a timezone-aware UTC datetime.")
    if offset != _ZERO_OFFSET:
        raise ValueError(f"Field '{field_name}' must have a UTC offset of 0.")


def _require_currency(value: str) -> None:
    if not _CURRENCY_RE.match(value):
        raise ValueError(f"Field 'currency' must match ^[A-Z]{{3}}$, got {value!r}.")


def _require_market_code(value: str) -> None:
    if not _MARKET_CODE_RE.match(value):
        raise ValueError(f"Field 'market_code' must match ^[a-z]{{2,4}}$, got {value!r}.")


def _freeze_value(value: object) -> object:
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze_value(v) for k, v in value.items()})
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return tuple(_freeze_value(v) for v in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_value(v) for v in value)
    return value


def _freeze_mapping(mapping: Mapping[str, object]) -> Mapping[str, object]:
    return MappingProxyType({str(k): _freeze_value(v) for k, v in mapping.items()})


def _hashable(value: object) -> object:
    if isinstance(value, Mapping):
        return tuple(sorted((str(k), _hashable(v)) for k, v in value.items()))
    if isinstance(value, tuple):
        return tuple(_hashable(v) for v in value)
    if isinstance(value, frozenset):
        return frozenset(_hashable(v) for v in value)
    return value


def _hash_dataclass(instance: object) -> int:
    return hash(tuple(_hashable(getattr(instance, f.name)) for f in fields(instance)))  # type: ignore[arg-type]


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
        _require_market_code(self.market_code)
        _require_currency(self.currency)
        _require_utc(self.known_at_ts_utc, "known_at_ts_utc")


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
        _require_market_code(self.market_code)
        _require_utc(self.known_at_ts_utc, "known_at_ts_utc")
        if not (self.low <= self.open <= self.high and self.low <= self.close <= self.high):
            raise ValueError(
                f"OHLC invariant violated: open={self.open}, high={self.high}, "
                f"low={self.low}, close={self.close}."
            )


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
        _require_market_code(self.market_code)
        if self.strike <= 0:
            raise ValueError(f"Field 'strike' must be > 0, got {self.strike}.")
        if self.multiplier <= 0:
            raise ValueError(f"Field 'multiplier' must be > 0, got {self.multiplier}.")
        _require_utc(self.known_at_ts_utc, "known_at_ts_utc")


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
        _require_market_code(self.market_code)
        _require_utc(self.as_of_ts_utc, "as_of_ts_utc")
        _require_utc(self.known_at_ts_utc, "known_at_ts_utc")
        if self.bid is not None and self.ask is not None and self.bid > self.ask:
            raise ValueError(f"Field 'bid' ({self.bid}) must be <= 'ask' ({self.ask}).")


@dataclass(frozen=True, slots=True)
class CorporateAction:
    action_id: UUID
    underlying_id: UUID
    market_code: str
    action_type: CorporateActionType
    effective_date: date
    ratio_numerator: Decimal | None
    ratio_denominator: Decimal | None
    details: Mapping[str, object]
    known_at_ts_utc: datetime

    def __post_init__(self) -> None:
        _require_market_code(self.market_code)
        _require_utc(self.known_at_ts_utc, "known_at_ts_utc")
        object.__setattr__(self, "details", _freeze_mapping(self.details))

    def __hash__(self) -> int:
        return _hash_dataclass(self)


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
        _require_market_code(self.market_code)
        _require_utc(self.known_at_ts_utc, "known_at_ts_utc")
        object.__setattr__(self, "details", _freeze_mapping(self.details))

    def __hash__(self) -> int:
        return _hash_dataclass(self)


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
        _require_market_code(self.market_code)
        _require_currency(self.currency)
        _require_utc(self.known_at_ts_utc, "known_at_ts_utc")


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
        _require_market_code(self.market_code)
        _require_utc(self.known_at_ts_utc, "known_at_ts_utc")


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
        _require_utc(self.occurred_at_utc, "occurred_at_utc")
        _require_utc(self.next_attempt_at_utc, "next_attempt_at_utc")
        if self.published_at_utc is not None:
            _require_utc(self.published_at_utc, "published_at_utc")
        object.__setattr__(self, "payload", _freeze_mapping(self.payload))
        object.__setattr__(self, "headers", _freeze_mapping(self.headers))

    def __hash__(self) -> int:
        return _hash_dataclass(self)


@dataclass(frozen=True, slots=True)
class ClaimedOutboxEvent:
    """Outbox event leased to a specific relay worker with a fencing token (design.md §10.1)."""

    event: OutboxEvent
    lease_token: UUID
    locked_by: str
    locked_until_utc: datetime

    def __post_init__(self) -> None:
        if not self.locked_by.strip():
            raise ValueError("locked_by must not be empty")
        _require_utc(self.locked_until_utc, "locked_until_utc")


@dataclass(frozen=True, slots=True)
class AuditEntry:
    audit_id: UUID
    timestamp_utc: datetime
    category: AuditCategory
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
        _require_utc(self.timestamp_utc, "timestamp_utc")
        if self.market_code is not None:
            _require_market_code(self.market_code)
        if self.triggered_rules is not None:
            object.__setattr__(self, "triggered_rules", tuple(self.triggered_rules))
        if self.usage_tokens is not None:
            object.__setattr__(self, "usage_tokens", _freeze_mapping(self.usage_tokens))
        object.__setattr__(self, "details", _freeze_mapping(self.details))

    def __hash__(self) -> int:
        return _hash_dataclass(self)
