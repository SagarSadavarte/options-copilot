"""Runtime market visibility gate enforcing enabled, go_live, effective_date, and APP_ENV."""

from __future__ import annotations

from enum import StrEnum
from zoneinfo import ZoneInfo

from options_copilot.core.config.market_profile import MarketProfile, MarketProfileRegistry
from options_copilot.core.errors import ConfigurationError, MarketUnavailableError
from options_copilot.core.ports.clock import Clock


class AppEnv(StrEnum):
    DEV = "dev"
    STAGING = "staging"
    PROD = "prod"


def parse_app_env(value: str | AppEnv) -> AppEnv:
    """Parse APP_ENV into AppEnv, failing closed with ConfigurationError on unknown/empty input."""
    if isinstance(value, AppEnv):
        return value
    normalized = value.strip().lower()
    if not normalized:
        raise ConfigurationError("APP_ENV must be set to one of: dev, staging, prod.")
    try:
        return AppEnv(normalized)
    except ValueError as exc:
        raise ConfigurationError(
            f"Invalid APP_ENV {value!r}; expected one of: dev, staging, prod."
        ) from exc


class MarketGate:
    """Filters and checks market visibility without exposing enumeration details."""

    def __init__(
        self,
        registry: MarketProfileRegistry,
        *,
        app_env: str | AppEnv,
        clock: Clock,
    ) -> None:
        self._registry = registry
        self._env = parse_app_env(app_env)
        self._clock = clock

    @property
    def app_env(self) -> AppEnv:
        return self._env

    def is_visible(self, profile: MarketProfile) -> bool:
        if not profile.enabled:
            return False
        if self._env is AppEnv.PROD:
            if not profile.go_live:
                return False
            local_today = self._clock.now_utc().astimezone(ZoneInfo(profile.timezone)).date()
            return local_today >= profile.effective_date
        return True

    def list_visible(self) -> tuple[MarketProfile, ...]:
        return tuple(p for p in self._registry.all() if self.is_visible(p))

    def require_visible(self, market_code: str) -> MarketProfile:
        profile = self._registry.get(market_code)
        if profile is None or not self.is_visible(profile):
            raise MarketUnavailableError
        return profile
