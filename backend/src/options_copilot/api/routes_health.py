"""Health and readiness FastAPI routes (REQ-017, REQ-019, T-022)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response, status

from options_copilot.api.dependencies import get_readiness_check_use_case
from options_copilot.api.schemas import HealthStatus, ReadinessChecks, ReadinessStatus
from options_copilot.application.health import ReadinessCheckUseCase

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthStatus, operation_id="healthLive")
async def health_live() -> HealthStatus:
    return HealthStatus(status="ok")


@router.get(
    "/health/ready",
    response_model=ReadinessStatus,
    operation_id="healthReady",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessStatus}},
)
async def health_ready(
    response: Response,
    use_case: Annotated[ReadinessCheckUseCase[Any], Depends(get_readiness_check_use_case)],
) -> ReadinessStatus:
    result = await use_case.execute()
    response.status_code = (
        status.HTTP_200_OK if result.ready else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return ReadinessStatus(
        status="ready" if result.ready else "not_ready",
        checks=ReadinessChecks(
            database=result.database,
            redis=result.redis,
            market_profiles=result.market_profiles,
            partitions=result.partitions,
            live_markets=result.live_markets,
        ),
    )
