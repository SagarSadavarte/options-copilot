"""Runtime configuration loaded from environment variables (CR-SEC-002, T-023)."""

from __future__ import annotations

from pathlib import Path
from typing import Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from options_copilot.core.config.gate import AppEnv, parse_app_env
from options_copilot.core.errors import ConfigurationError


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
    outbox_max_attempts: int = 5
    outbox_poll_interval_seconds: float = 1.0

    publish_timeout_seconds: float = 5.0
    lock_timeout_seconds: float = 10.0
    statement_timeout_seconds: float = 10.0
    idle_in_transaction_session_timeout_seconds: float = 15.0

    partition_months_ahead: int = 3
    min_future_partitions: int = 2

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
        if (
            self.publish_timeout_seconds <= 0
            or self.lock_timeout_seconds <= 0
            or self.statement_timeout_seconds <= 0
            or self.idle_in_transaction_session_timeout_seconds <= 0
        ):
            raise ValueError("All relay timeouts must be positive")
        if not (self.publish_timeout_seconds < self.lock_timeout_seconds):
            raise ValueError(
                "publish_timeout_seconds must be strictly less than lock_timeout_seconds"
            )
        if not (self.lock_timeout_seconds < self.idle_in_transaction_session_timeout_seconds):
            raise ValueError(
                "lock_timeout_seconds must be strictly less than "
                "idle_in_transaction_session_timeout_seconds"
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
