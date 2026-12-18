"""FastAPI dependency placeholders wired by bootstrap/ (contract #8: no adapters here)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Header

from options_copilot.application.health import ReadinessCheckUseCase
from options_copilot.application.markets import GetMarketUseCase, ListMarketsUseCase

_UNWIRED_MSG = "Dependency not wired by bootstrap composition root."


def get_list_markets_use_case() -> ListMarketsUseCase:
    raise RuntimeError(_UNWIRED_MSG)


def get_get_market_use_case() -> GetMarketUseCase:
    raise RuntimeError(_UNWIRED_MSG)


def get_readiness_check_use_case() -> ReadinessCheckUseCase[Any]:
    raise RuntimeError(_UNWIRED_MSG)


def get_correlation_id_header(
    x_correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
) -> str | None:
    """Optional incoming correlation ID header for tracing compatibility."""
    return x_correlation_id
