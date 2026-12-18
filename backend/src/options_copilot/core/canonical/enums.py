"""Canonical enumerations matching shared.*/system.* DDL and OpenAPI v1."""

from __future__ import annotations

from enum import StrEnum


class OptionType(StrEnum):
    CALL = "call"
    PUT = "put"


class ExerciseStyle(StrEnum):
    AMERICAN = "american"
    EUROPEAN = "european"


class SettlementType(StrEnum):
    CASH = "cash"
    PHYSICAL = "physical"


class SettlementTiming(StrEnum):
    AM = "AM"
    PM = "PM"


class IvStatus(StrEnum):
    PENDING = "PENDING"
    VALID = "VALID"
    INVALID = "INVALID"
    BELOW_INTRINSIC = "BELOW_INTRINSIC"
    NO_CONVERGENCE = "NO_CONVERGENCE"


class UnderlyingStatus(StrEnum):
    ACTIVE = "active"
    DELISTED = "delisted"
    MERGED = "merged"
    RENAMED = "renamed"


class ContractStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    ADJUSTED = "adjusted"
    DELISTED = "delisted"


class InstrumentClass(StrEnum):
    EQUITY = "equity"
    ETF = "etf"
    INDEX = "index"


class CorporateEventType(StrEnum):
    EARNINGS = "earnings"
    EX_DIVIDEND = "ex_dividend"


class EventStatus(StrEnum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class EventTiming(StrEnum):
    BMO = "BMO"
    AMC = "AMC"
    INTRADAY = "INTRADAY"
    UNKNOWN = "UNKNOWN"


class DividendType(StrEnum):
    REGULAR = "regular"
    SPECIAL = "special"


class DividendStatus(StrEnum):
    DECLARED = "declared"
    CANCELLED = "cancelled"


class DayCountConvention(StrEnum):
    ACT_365F = "ACT/365F"
    ACT_360 = "ACT/360"
    ACT_ACT = "ACT/ACT"
    ACT_252 = "ACT/252"


class OutboxStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    PUBLISHED = "PUBLISHED"
    DEAD_LETTER = "DEAD_LETTER"


class RegulatoryMode(StrEnum):
    EDUCATION_ONLY = "education_only"
    LICENSED_RA_IA = "licensed_ra_ia"


class DataDelayMode(StrEnum):
    REALTIME = "realtime"
    DELAYED = "delayed"
    EOD = "eod"
    LAGGED_EDUCATION = "lagged_education"


class CorporateActionType(StrEnum):
    SPLIT = "split"
    REVERSE_SPLIT = "reverse_split"
    MERGER = "merger"
    SPINOFF = "spinoff"
    NAME_CHANGE = "name_change"
    TICKER_CHANGE = "ticker_change"
    SPECIAL_DIVIDEND = "special_dividend"
    DELISTING = "delisting"
    SYMBOL_ADJUSTMENT = "symbol_adjustment"
    OTHER = "other"


class CorporateActionStatus(StrEnum):
    ANNOUNCED = "announced"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class AuditCategory(StrEnum):
    SYSTEM = "SYSTEM"
    OUTBOX_DEAD_LETTER = "OUTBOX_DEAD_LETTER"
    COMPLIANCE_DECISION = "COMPLIANCE_DECISION"
    AI_GENERATION = "AI_GENERATION"
    AUTH = "AUTH"
    TENANT_MISMATCH = "TENANT_MISMATCH"
    MARKET_CONFIG = "MARKET_CONFIG"
    DATA_INGEST = "DATA_INGEST"
