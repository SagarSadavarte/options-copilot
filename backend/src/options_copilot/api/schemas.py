"""Pydantic v2 API response DTOs matching contracts/openapi-v1.yaml (design.md §7, T-020)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from options_copilot.core.canonical.enums import DataDelayMode, RegulatoryMode


class HealthStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["ok"]


class ReadinessChecks(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    database: bool
    redis: bool
    market_profiles: bool
    partitions: bool
    live_markets: bool


class ReadinessStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["ready", "not_ready"]
    checks: ReadinessChecks


class MarketSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    market_code: str
    name: str
    profile_version: str
    effective_date: date
    currency: str
    timezone: str
    trading_calendar: str
    regulatory_mode: RegulatoryMode
    data_delay_mode: DataDelayMode
    allowed_features: dict[str, bool]


class MarketsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    markets: list[MarketSummary]


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    message: str
