"""Integration tests for /health/live and /health/ready against Postgres 16 + Redis 7 (T-024)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from options_copilot.bootstrap.api_app import create_app
from options_copilot.bootstrap.settings import Settings
from options_copilot.core.config.gate import AppEnv
from tests.integration.conftest import MemberLogins, run_alembic

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"


class _FixedClock:
    def __init__(self, today: date) -> None:
        self._today = today

    def now_utc(self) -> datetime:
        return datetime(self._today.year, self._today.month, self._today.day, 12, 0, tzinfo=UTC)

    def today_utc(self) -> date:
        return self._today


@pytest.fixture(scope="module")
def health_api_env(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> MemberLogins:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)
    return logins


async def _probe(
    settings: Settings,
    *,
    clock: object | None = None,
    event_publisher: object | None = None,
) -> tuple[int, dict[str, object], int, dict[str, object]]:
    kwargs: dict[str, object] = {
        "span_exporter": InMemorySpanExporter(),
        "set_global_otel": False,
    }
    if clock is not None:
        kwargs["clock"] = clock
    if event_publisher is not None:
        kwargs["event_publisher"] = event_publisher
    app = create_app(settings, container_kwargs=kwargs)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        live = await client.get("/health/live")
        ready = await client.get("/health/ready")
        return live.status_code, live.json(), ready.status_code, ready.json()


def test_health_ready_healthy_and_all_failure_modes(
    health_api_env: MemberLogins,
    redis_url: str,
) -> None:
    """AC-014: Healthy dev -> 200; DB/Redis/partitions/prod-live failures -> 503 while live=200."""
    logins = health_api_env

    async def _run() -> None:
        # Healthy (dev, svc_api_login, real Redis, real profiles, >= 2 future partitions from 0004)
        live_s, live_b, ready_s, ready_b = await _probe(
            Settings(
                app_env=AppEnv.DEV,
                database_url=logins.api_url,
                redis_url=redis_url,
                markets_dir=REAL_MARKETS_DIR,
            )
        )
        assert live_s == 200 and live_b == {"status": "ok"}
        assert ready_s == 200
        assert ready_b == {
            "status": "ready",
            "checks": {
                "database": True,
                "redis": True,
                "market_profiles": True,
                "partitions": True,
                "live_markets": True,
            },
        }

        # 1. Database unreachable
        ls, _, rs, rb = await _probe(
            Settings(
                app_env=AppEnv.DEV,
                database_url="postgresql+asyncpg://svc_api_login@127.0.0.1:1/missing",
                redis_url=redis_url,
                markets_dir=REAL_MARKETS_DIR,
            )
        )
        assert ls == 200 and rs == 503
        assert rb["status"] == "not_ready"
        assert rb["checks"]["database"] is False  # type: ignore[index]

        # 2. Redis unreachable
        ls, _, rs, rb = await _probe(
            Settings(
                app_env=AppEnv.DEV,
                database_url=logins.api_url,
                redis_url="redis://127.0.0.1:1/0",
                markets_dir=REAL_MARKETS_DIR,
            )
        )
        assert ls == 200 and rs == 503
        assert rb["status"] == "not_ready"
        assert rb["checks"]["redis"] is False  # type: ignore[index]
        assert rb["checks"]["database"] is True  # type: ignore[index]

        # 3. Insufficient future partitions (clock shifted far into future)
        ls, _, rs, rb = await _probe(
            Settings(
                app_env=AppEnv.DEV,
                database_url=logins.api_url,
                redis_url=redis_url,
                markets_dir=REAL_MARKETS_DIR,
            ),
            clock=_FixedClock(date(2035, 6, 15)),
        )
        assert ls == 200 and rs == 503
        assert rb["status"] == "not_ready"
        assert rb["checks"]["partitions"] is False  # type: ignore[index]
        assert rb["checks"]["database"] is True  # type: ignore[index]

        # 4. Production with zero live markets
        class _StubPublisher:
            async def publish(self, event: object) -> None:
                return None

        ls, _, rs, rb = await _probe(
            Settings(
                app_env=AppEnv.PROD,
                database_url=logins.api_url,
                redis_url=redis_url,
                markets_dir=REAL_MARKETS_DIR,
            ),
            event_publisher=_StubPublisher(),
        )
        assert ls == 200 and rs == 503
        assert rb["status"] == "not_ready"
        assert rb["checks"]["live_markets"] is False  # type: ignore[index]
        assert rb["checks"]["database"] is True  # type: ignore[index]
        assert rb["checks"]["redis"] is True  # type: ignore[index]

    asyncio.run(_run())
