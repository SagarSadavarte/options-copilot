"""Markets FastAPI routes (REQ-006, REQ-017, AC-006, T-022)."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from options_copilot.api.dependencies import (
    get_correlation_id_header,
    get_get_market_use_case,
    get_list_markets_use_case,
)
from options_copilot.api.schemas import ErrorResponse, MarketsResponse, MarketSummary
from options_copilot.application.markets import GetMarketUseCase, ListMarketsUseCase
from options_copilot.core.config.market_profile import MarketProfile
from options_copilot.core.errors import MarketUnavailableError

router = APIRouter(prefix="/api/v1", tags=["markets"])

_MARKET_CODE_RE = re.compile(r"^[a-z]{2,4}$")

_MARKET_NOT_FOUND_BODY = ErrorResponse(
    code="MARKET_NOT_FOUND",
    message="Market not found.",
).model_dump()

_INVALID_MARKET_CODE_BODY = ErrorResponse(
    code="INVALID_MARKET_CODE",
    message="Invalid market code.",
).model_dump()


def _to_market_summary(profile: MarketProfile) -> MarketSummary:
    return MarketSummary(
        market_code=profile.market_code,
        name=profile.name,
        profile_version=profile.profile_version,
        effective_date=profile.effective_date,
        currency=profile.currency,
        timezone=profile.timezone,
        trading_calendar=profile.trading_calendar,
        regulatory_mode=profile.regulatory_mode,
        data_delay_mode=profile.data_delay_policy.mode,
        allowed_features=dict(profile.compliance_profile.allowed_features),
    )


@router.get("/markets", response_model=MarketsResponse, operation_id="listMarkets")
async def list_markets(
    use_case: Annotated[ListMarketsUseCase, Depends(get_list_markets_use_case)],
    _correlation_id: Annotated[str | None, Depends(get_correlation_id_header)] = None,
) -> MarketsResponse:
    profiles = await use_case.execute()
    return MarketsResponse(markets=[_to_market_summary(p) for p in profiles])


@router.get(
    "/markets/{code}",
    response_model=MarketSummary,
    operation_id="getMarket",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def get_market(
    code: str,
    use_case: Annotated[GetMarketUseCase, Depends(get_get_market_use_case)],
    _correlation_id: Annotated[str | None, Depends(get_correlation_id_header)] = None,
) -> MarketSummary | JSONResponse:
    if not _MARKET_CODE_RE.match(code):
        return JSONResponse(status_code=422, content=_INVALID_MARKET_CODE_BODY)
    try:
        profile = await use_case.execute(code)
    except MarketUnavailableError:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=_MARKET_NOT_FOUND_BODY,
        )
    return _to_market_summary(profile)
