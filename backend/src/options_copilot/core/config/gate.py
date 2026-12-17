"""Runtime market visibility gate enforcing enabled, go_live, and APP_ENV (REQ-006)."""

from __future__ import annotations

from options_copilot.core.config.market_profile import MarketProfile, MarketProfileRegistry
from options_copilot.core.errors import MarketUnavailableError


class MarketGate:
    """Filters and checks market visibility without exposing enumeration details."""

    def __init__(self, registry: MarketProfileRegistry, *, app_env: str) -> None:
        self._registry = registry
        self._is_prod = app_env.lower() == "prod"

    def is_visible(self, profile: MarketProfile) -> bool:
        if not profile.enabled:
            return False
        return not (self._is_prod and not profile.go_live)

    def list_visible(self) -> tuple[MarketProfile, ...]:
        return tuple(p for p in self._registry.all() if self.is_visible(p))

    def require_visible(self, market_code: str) -> MarketProfile:
        profile = self._registry.get(market_code)
        if profile is None or not self.is_visible(profile):
            raise MarketUnavailableError
        return profile
