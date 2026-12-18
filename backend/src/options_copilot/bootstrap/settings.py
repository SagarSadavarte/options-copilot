"""Runtime configuration loaded from environment variables (CR-SEC-002, T-023)."""

from __future__ import annotations

import math
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from options_copilot.core.config.gate import AppEnv, parse_app_env
from options_copilot.core.errors import ConfigurationError


def seconds_to_ms(value: float | int, *, name: str = "timeout") -> int:
    """Convert positive finite seconds to exact integer milliseconds via Decimal.

    Rejects booleans, non-finite values (NaN/Inf), values <= 0, and sub-millisecond
    remainders (e.g. 5.0001s) to avoid ambiguous binary-float rounding (design.md §10).
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a positive number")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    try:
        scaled = Decimal(str(value)) * Decimal(1000)
    except InvalidOperation as exc:
        raise ValueError(f"{name} must be a valid finite number") from exc
    if scaled != scaled.to_integral_value():
        raise ValueError(
            f"{name} ({value!r}s) has sub-millisecond precision; specify exact milliseconds"
        )
    ms = int(scaled)
    if ms < 1:
        raise ValueError(f"{name} must be at least 1 millisecond")
    return ms


def _default_markets_dir() -> Path:
    return Path(__file__).resolve().parents[4] / "agentkit" / "project" / "config" / "markets"


class Settings(BaseSettings):
    """Application settings with strict timeout ordering and zero default credentials."""

    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False)

    app_env: AppEnv = AppEnv.DEV
    service_name: str = "options-copilot-api"
    app_version: str = "0.1.0"

    database_url: str
    redis_url: str
    markets_dir: Path = Field(default_factory=_default_markets_dir)
    otlp_endpoint: str | None = None

    db_pool_size: int = 5
    db_max_overflow: int = 10
    redis_key_prefix: str = ""

    outbox_batch_size: int = 50
    outbox_claim_batch_size: int | None = None
    outbox_max_attempts: int = 5
    outbox_poll_interval_seconds: float = 1.0
    lease_duration_seconds: float = 30.0
    outbox_lease_safety_margin_seconds: float = 2.0

    publish_timeout_seconds: float = 5.0
    lock_timeout_seconds: float = 10.0
    statement_timeout_seconds: float = 10.0
    idle_in_transaction_session_timeout_seconds: float = 15.0

    partition_months_ahead: int = 3
    min_future_partitions: int = 2

    @property
    def publish_timeout_ms(self) -> int:
        return seconds_to_ms(self.publish_timeout_seconds, name="publish_timeout_seconds")

    @property
    def lock_timeout_ms(self) -> int:
        return seconds_to_ms(self.lock_timeout_seconds, name="lock_timeout_seconds")

    @property
    def statement_timeout_ms(self) -> int:
        return seconds_to_ms(self.statement_timeout_seconds, name="statement_timeout_seconds")

    @property
    def idle_in_transaction_session_timeout_ms(self) -> int:
        return seconds_to_ms(
            self.idle_in_transaction_session_timeout_seconds,
            name="idle_in_transaction_session_timeout_seconds",
        )

    @property
    def lease_duration_ms(self) -> int:
        return seconds_to_ms(self.lease_duration_seconds, name="lease_duration_seconds")

    @property
    def outbox_lease_safety_margin_ms(self) -> int:
        if (
            isinstance(self.outbox_lease_safety_margin_seconds, bool)
            or not math.isfinite(self.outbox_lease_safety_margin_seconds)
            or self.outbox_lease_safety_margin_seconds < 0
        ):
            raise ValueError("outbox_lease_safety_margin_seconds must be non-negative")
        try:
            scaled = Decimal(str(self.outbox_lease_safety_margin_seconds)) * Decimal(1000)
        except InvalidOperation as exc:
            raise ValueError(
                "outbox_lease_safety_margin_seconds must specify exact milliseconds"
            ) from exc
        if scaled != scaled.to_integral_value():
            raise ValueError("outbox_lease_safety_margin_seconds must specify exact milliseconds")
        return int(scaled)

    @field_validator("app_env", mode="before")
    @classmethod
    def _validate_app_env(cls, value: object) -> AppEnv:
        if isinstance(value, (str, AppEnv)):
            try:
                return parse_app_env(value)
            except ConfigurationError as exc:
                raise ValueError(str(exc)) from exc
        raise ValueError("APP_ENV must be one of: dev, staging, prod.")

    @model_validator(mode="after")
    def _validate_invariants(self) -> Self:
        if not self.database_url.strip():
            raise ValueError("database_url must not be empty")
        if not self.redis_url.strip():
            raise ValueError("redis_url must not be empty")
        publish_ms = seconds_to_ms(self.publish_timeout_seconds, name="publish_timeout_seconds")
        lock_ms = seconds_to_ms(self.lock_timeout_seconds, name="lock_timeout_seconds")
        statement_ms = seconds_to_ms(
            self.statement_timeout_seconds, name="statement_timeout_seconds"
        )
        idle_ms = seconds_to_ms(
            self.idle_in_transaction_session_timeout_seconds,
            name="idle_in_transaction_session_timeout_seconds",
        )
        lease_ms = seconds_to_ms(self.lease_duration_seconds, name="lease_duration_seconds")
        safety_ms = self.outbox_lease_safety_margin_ms
        if not (publish_ms < lease_ms):
            raise ValueError(
                "publish_timeout_seconds must be strictly less than lease_duration_seconds "
                f"after millisecond conversion ({publish_ms}ms vs {lease_ms}ms)"
            )
        if not (publish_ms + safety_ms < lease_ms):
            raise ValueError(
                "publish_timeout_ms + outbox_lease_safety_margin_ms must be strictly less "
                f"than lease_duration_ms ({publish_ms + safety_ms}ms vs {lease_ms}ms)"
            )
        if self.outbox_claim_batch_size is not None:
            if self.outbox_claim_batch_size < 1:
                raise ValueError("outbox_claim_batch_size must be >= 1")
            if self.outbox_claim_batch_size * publish_ms >= lease_ms:
                raise ValueError(
                    "outbox_claim_batch_size * publish_timeout_ms must be strictly less than "
                    f"lease_duration_ms ({self.outbox_claim_batch_size * publish_ms}ms vs "
                    f"{lease_ms}ms)"
                )
        if not (publish_ms < lock_ms):
            raise ValueError(
                "publish_timeout_seconds must be strictly less than lock_timeout_seconds "
                f"after millisecond conversion ({publish_ms}ms vs {lock_ms}ms)"
            )
        if not (lock_ms < idle_ms):
            raise ValueError(
                "lock_timeout_seconds must be strictly less than "
                "idle_in_transaction_session_timeout_seconds "
                f"after millisecond conversion ({lock_ms}ms vs {idle_ms}ms)"
            )
        if not (statement_ms < idle_ms):
            raise ValueError(
                "statement_timeout_seconds must be strictly less than "
                "idle_in_transaction_session_timeout_seconds "
                f"after millisecond conversion ({statement_ms}ms vs {idle_ms}ms)"
            )
        if self.outbox_batch_size < 1:
            raise ValueError("outbox_batch_size must be >= 1")
        if self.outbox_max_attempts < 1:
            raise ValueError("outbox_max_attempts must be >= 1")
        if self.outbox_poll_interval_seconds <= 0:
            raise ValueError("outbox_poll_interval_seconds must be positive")
        if self.partition_months_ahead < 0 or self.min_future_partitions < 0:
            raise ValueError("Partition month counts must be non-negative")
        return self
