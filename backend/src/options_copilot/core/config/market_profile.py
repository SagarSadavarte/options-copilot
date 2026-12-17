"""Immutable typed MarketProfile models and registry (REQ-004)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from options_copilot.core.canonical.enums import (
    DataDelayMode,
    DayCountConvention,
    ExerciseStyle,
    RegulatoryMode,
    SettlementTiming,
    SettlementType,
)


@dataclass(frozen=True, slots=True)
class ExerciseStyleByClass:
    equity: ExerciseStyle
    etf: ExerciseStyle
    index: ExerciseStyle


@dataclass(frozen=True, slots=True)
class SettlementTypeByClass:
    equity: SettlementType
    etf: SettlementType
    index: SettlementType


@dataclass(frozen=True, slots=True)
class SettlementTimingByClass:
    equity: SettlementTiming
    etf: SettlementTiming
    index: SettlementTiming


@dataclass(frozen=True, slots=True)
class ContractMultiplierConfig:
    mode: str
    default_value: int | None
    source: str


@dataclass(frozen=True, slots=True)
class ExpiryScheduleConfig:
    monthly: str
    holiday_rule: str
    daily: str | None = None
    weekly: str | None = None


@dataclass(frozen=True, slots=True)
class RiskFreeRateSourceConfig:
    name: str
    day_count_convention: DayCountConvention
    tenors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DividendHandlingConfig:
    equity: str
    etf: str
    index: str


@dataclass(frozen=True, slots=True)
class DataVendorConfig:
    primary: str
    status: str
    historical_backfill: str | None = None
    corporate_events: str | None = None


@dataclass(frozen=True, slots=True)
class DataDelayPolicyConfig:
    mode: DataDelayMode
    min_delay_minutes: int
    min_lag_days: int
    applies_when_regulatory_mode: tuple[RegulatoryMode, ...] = ()


@dataclass(frozen=True, slots=True)
class ComplianceRulesConfig:
    recommendation_patterns: tuple[re.Pattern[str], ...]
    certainty_claims: tuple[re.Pattern[str], ...]
    target_and_timing_claims: tuple[re.Pattern[str], ...]


@dataclass(frozen=True, slots=True)
class ComplianceProfileConfig:
    jurisdiction: str
    legal_review_status: str
    disclaimer_text: str
    rules: ComplianceRulesConfig
    required_labels: tuple[str, ...]
    allowed_features: Mapping[str, bool]

    def __post_init__(self) -> None:
        def _deep_freeze(value: object) -> object:
            if isinstance(value, Mapping):
                return MappingProxyType({k: _deep_freeze(v) for k, v in value.items()})
            if isinstance(value, list):
                return tuple(_deep_freeze(v) for v in value)
            if isinstance(value, set):
                return frozenset(_deep_freeze(v) for v in value)
            return value

        object.__setattr__(
            self,
            "allowed_features",
            _deep_freeze(self.allowed_features),
        )


@dataclass(frozen=True, slots=True)
class TickerFormatConfig:
    underlying_pattern: re.Pattern[str]
    option_contract_standard: str
    examples: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MarketProfile:
    market_code: str
    name: str
    profile_version: str
    effective_date: date
    enabled: bool
    go_live: bool
    regulatory_mode: RegulatoryMode
    exercise_style: ExerciseStyleByClass
    settlement_type: SettlementTypeByClass
    settlement_timing: SettlementTimingByClass
    contract_multiplier: ContractMultiplierConfig
    currency: str
    timezone: str
    trading_calendar: str
    expiry_schedule: ExpiryScheduleConfig
    risk_free_rate_source: RiskFreeRateSourceConfig
    dividend_handling: DividendHandlingConfig
    data_vendor: DataVendorConfig
    data_delay_policy: DataDelayPolicyConfig
    compliance_profile: ComplianceProfileConfig
    ticker_format: TickerFormatConfig


@dataclass(frozen=True, slots=True)
class MarketProfileRegistry:
    _profiles: Mapping[str, MarketProfile]

    def __post_init__(self) -> None:
        object.__setattr__(self, "_profiles", MappingProxyType(dict(self._profiles)))

    def get(self, market_code: str) -> MarketProfile | None:
        return self._profiles.get(market_code)

    def all(self) -> tuple[MarketProfile, ...]:
        return tuple(self._profiles[k] for k in sorted(self._profiles))

    def codes(self) -> tuple[str, ...]:
        return tuple(sorted(self._profiles))

    def __len__(self) -> int:
        return len(self._profiles)

    def __contains__(self, market_code: object) -> bool:
        return market_code in self._profiles
