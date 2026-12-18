"""Market visibility query use cases delegating to MarketGate (REQ-006, T-021)."""

from __future__ import annotations

from options_copilot.core.config.gate import MarketGate
from options_copilot.core.config.market_profile import MarketProfile


class ListMarketsUseCase:
    """Returns all markets visible in the current APP_ENV via MarketGate."""

    def __init__(self, gate: MarketGate) -> None:
        self._gate = gate

    async def execute(self) -> tuple[MarketProfile, ...]:
        return self._gate.list_visible()


class GetMarketUseCase:
    """Returns a single visible market or raises identical MarketUnavailableError."""

    def __init__(self, gate: MarketGate) -> None:
        self._gate = gate

    async def execute(self, market_code: str) -> MarketProfile:
        return self._gate.require_visible(market_code)
