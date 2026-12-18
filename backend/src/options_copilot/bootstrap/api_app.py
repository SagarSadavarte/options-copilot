"""FastAPI application factory with lifespan initialization and correlation-ID middleware."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, Response

from options_copilot.adapters.observability.otel import (
    instrument_fastapi_app,
    reset_correlation_id,
    set_correlation_id,
)
from options_copilot.api.dependencies import (
    get_get_market_use_case,
    get_list_markets_use_case,
    get_readiness_check_use_case,
)
from options_copilot.api.routes_health import router as health_router
from options_copilot.api.routes_markets import router as markets_router
from options_copilot.bootstrap.container import Container, build_container
from options_copilot.bootstrap.settings import Settings


def create_app(
    settings: Settings | None = None,
    *,
    container_kwargs: Mapping[str, Any] | None = None,
    instrument_fastapi: bool = True,
) -> FastAPI:
    """Create a configured FastAPI application whose lifespan owns the DI container."""
    extra_kwargs = dict(container_kwargs) if container_kwargs else {}
    # Standalone uvicorn --factory calls create_app() with settings=None; register globals once.
    if settings is None and "set_global_otel" not in extra_kwargs:
        extra_kwargs["set_global_otel"] = True

    @asynccontextmanager
    async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
        resolved_settings = settings if settings is not None else Settings()  # type: ignore[call-arg]
        container: Container = build_container(
            resolved_settings,
            **extra_kwargs,
        )
        app.state.container = container
        app.dependency_overrides[get_list_markets_use_case] = lambda: container.list_markets
        app.dependency_overrides[get_get_market_use_case] = lambda: container.get_market
        app.dependency_overrides[get_readiness_check_use_case] = lambda: container.readiness_check
        try:
            yield
        finally:
            await container.shutdown()

    app = FastAPI(
        title="Options Copilot API",
        version=settings.app_version if settings is not None else "0.1.0",
        lifespan=_lifespan,
    )

    @app.middleware("http")
    async def _correlation_id_and_metrics_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid4())
        token = set_correlation_id(correlation_id)
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("correlation_id")
            reset_correlation_id(token)
        elapsed = time.perf_counter() - started
        container: Container | None = getattr(request.app.state, "container", None)
        if container is not None:
            route = request.scope.get("route")
            route_path = getattr(route, "path", request.url.path)
            container.observability.metrics.http_server_duration.record(
                elapsed,
                {"route": str(route_path), "status": response.status_code},
            )
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    app.include_router(health_router)
    app.include_router(markets_router)

    if instrument_fastapi:
        instrument_fastapi_app(app)

    return app
