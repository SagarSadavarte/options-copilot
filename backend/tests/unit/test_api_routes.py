"""Unit tests for FastAPI health and markets routers using ASGITransport (T-022)."""

from __future__ import annotations

import asyncio
import dataclasses
from datetime import UTC, date, datetime
from pathlib import Path

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from options_copilot.api.dependencies import (
    get_get_market_use_case,
    get_list_markets_use_case,
    get_readiness_check_use_case,
)
from options_copilot.api.routes_health import router as health_router
from options_copilot.api.routes_markets import router as markets_router
from options_copilot.application.health import ReadinessResult
from options_copilot.core.config.gate import AppEnv, MarketGate
from options_copilot.core.config.loader import MarketProfileLoader
from options_copilot.core.config.market_profile import MarketProfile, MarketProfileRegistry
from options_copilot.core.errors import MarketUnavailableError

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"
TODAY = date(2026, 6, 15)


class _FixedClock:
    def __init__(self, today: date) -> None:
        self._today = today

    def now_utc(self) -> datetime:
        return datetime(self._today.year, self._today.month, self._today.day, 12, 0, tzinfo=UTC)

    def today_utc(self) -> date:
        return self._today


class _FakeReadinessUseCase:
    def __init__(self, result: ReadinessResult) -> None:
        self._result = result

    async def execute(self) -> ReadinessResult:
        return self._result


class _FakeListMarketsUseCase:
    def __init__(self, gate: MarketGate) -> None:
        self._gate = gate

    async def execute(self) -> tuple[MarketProfile, ...]:
        return self._gate.list_visible()


class _FakeGetMarketUseCase:
    def __init__(self, gate: MarketGate) -> None:
        self._gate = gate

    async def execute(self, market_code: str) -> MarketProfile:
        return self._gate.require_visible(market_code)


def _build_app(
    *,
    readiness: ReadinessResult,
    gate: MarketGate,
) -> FastAPI:
    app = FastAPI()
    app.include_router(health_router)
    app.include_router(markets_router)
    app.dependency_overrides[get_readiness_check_use_case] = lambda: _FakeReadinessUseCase(
        readiness
    )
    app.dependency_overrides[get_list_markets_use_case] = lambda: _FakeListMarketsUseCase(gate)
    app.dependency_overrides[get_get_market_use_case] = lambda: _FakeGetMarketUseCase(gate)
    return app


def _load_real_us() -> MarketProfile:
    profile = MarketProfileLoader.load_all(REAL_MARKETS_DIR).get("us")
    assert profile is not None
    return profile


def test_health_live_and_ready_200_and_503() -> None:
    gate = MarketGate(MarketProfileRegistry({}), app_env=AppEnv.DEV, clock=_FixedClock(TODAY))
    healthy = ReadinessResult(
        ready=True,
        database=True,
        redis=True,
        market_profiles=True,
        partitions=True,
        live_markets=True,
    )
    unhealthy = ReadinessResult(
        ready=False,
        database=True,
        redis=False,
        market_profiles=True,
        partitions=True,
        live_markets=True,
    )

    async def _run() -> None:
        app_ok = _build_app(readiness=healthy, gate=gate)
        async with AsyncClient(
            transport=ASGITransport(app=app_ok), base_url="http://test"
        ) as client:
            live = await client.get("/health/live")
            assert live.status_code == 200
            assert live.json() == {"status": "ok"}

            ready = await client.get("/health/ready")
            assert ready.status_code == 200
            assert ready.json() == {
                "status": "ready",
                "checks": {
                    "database": True,
                    "redis": True,
                    "market_profiles": True,
                    "partitions": True,
                    "live_markets": True,
                },
            }

        app_bad = _build_app(readiness=unhealthy, gate=gate)
        async with AsyncClient(
            transport=ASGITransport(app=app_bad), base_url="http://test"
        ) as client:
            not_ready = await client.get("/health/ready")
            assert not_ready.status_code == 503
            assert not_ready.json() == {
                "status": "not_ready",
                "checks": {
                    "database": True,
                    "redis": False,
                    "market_profiles": True,
                    "partitions": True,
                    "live_markets": True,
                },
            }

    asyncio.run(_run())


def test_markets_list_get_no_leaks_and_identical_404() -> None:
    base = _load_real_us()
    not_live = dataclasses.replace(base, enabled=True, go_live=False, effective_date=TODAY)
    disabled = dataclasses.replace(
        base, market_code="ca", enabled=False, go_live=False, effective_date=TODAY
    )
    registry = MarketProfileRegistry({"us": not_live, "ca": disabled})
    healthy = ReadinessResult(True, True, True, True, True, True)

    dev_app = _build_app(
        readiness=healthy,
        gate=MarketGate(registry, app_env=AppEnv.DEV, clock=_FixedClock(TODAY)),
    )
    prod_app = _build_app(
        readiness=healthy,
        gate=MarketGate(registry, app_env=AppEnv.PROD, clock=_FixedClock(TODAY)),
    )

    async def _run() -> None:
        async with AsyncClient(
            transport=ASGITransport(app=dev_app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/markets", headers={"X-Correlation-ID": "corr-1"})
            assert resp.status_code == 200
            raw_text = resp.text
            assert "TODO-legal" not in raw_text
            assert "data_vendor" not in raw_text
            assert "legal_review_status" not in raw_text
            data = resp.json()
            assert list(data.keys()) == ["markets"]
            assert [m["market_code"] for m in data["markets"]] == ["us"]
            item = data["markets"][0]
            assert item["data_delay_mode"] == not_live.data_delay_policy.mode.value
            assert item["allowed_features"] == dict(not_live.compliance_profile.allowed_features)

            single = await client.get("/api/v1/markets/us")
            assert single.status_code == 200
            assert single.json() == item

            # Invalid market code syntax returns safe ErrorResponse 422 (not FastAPI detail).
            for bad in ("US_BAD", "a", "abcde"):
                invalid = await client.get(f"/api/v1/markets/{bad}")
                assert invalid.status_code == 422
                assert invalid.json() == {
                    "code": "INVALID_MARKET_CODE",
                    "message": "Invalid market code.",
                }

        async with AsyncClient(
            transport=ASGITransport(app=prod_app), base_url="http://test"
        ) as client:
            r_unknown = await client.get("/api/v1/markets/zz")
            r_disabled = await client.get("/api/v1/markets/ca")
            r_not_live = await client.get("/api/v1/markets/us")
            expected_err = {"code": "MARKET_NOT_FOUND", "message": "Market not found."}
            for r in (r_unknown, r_disabled, r_not_live):
                assert r.status_code == 404
                assert r.json() == expected_err

    asyncio.run(_run())


def test_unwired_dependencies_raise_runtime_error() -> None:
    for fn in (get_list_markets_use_case, get_get_market_use_case, get_readiness_check_use_case):
        try:
            fn()
        except RuntimeError:
            pass
        else:
            raise AssertionError(f"{fn.__name__} did not raise RuntimeError")
    # Ensure MarketUnavailableError is importable from core.errors as expected.
    assert issubclass(MarketUnavailableError, Exception)
