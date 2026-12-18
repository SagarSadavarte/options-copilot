"""Integration tests for /api/v1/markets against real Postgres 16 + Redis 7 (AC-006, T-024)."""

from __future__ import annotations

import asyncio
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
EXPECTED_404 = {"code": "MARKET_NOT_FOUND", "message": "Market not found."}


@pytest.fixture(scope="module")
def markets_api_env(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> MemberLogins:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)
    return logins


def test_markets_api_dev_and_prod_visibility_and_anti_enumeration(
    markets_api_env: MemberLogins,
    redis_url: str,
) -> None:
    """AC-006: dev shows us only; prod is empty; hidden/unknown 404s are byte-identical."""
    logins = markets_api_env

    async def _run() -> None:
        # APP_ENV=dev
        dev_settings = Settings(
            app_env=AppEnv.DEV,
            database_url=logins.api_url,
            redis_url=redis_url,
            markets_dir=REAL_MARKETS_DIR,
        )
        dev_app = create_app(
            dev_settings,
            container_kwargs={"span_exporter": InMemorySpanExporter(), "set_global_otel": False},
        )
        async with (
            dev_app.router.lifespan_context(dev_app),
            AsyncClient(transport=ASGITransport(app=dev_app), base_url="http://test") as client,
        ):
            lst = await client.get("/api/v1/markets", headers={"X-Correlation-ID": "corr-dev"})
            assert lst.status_code == 200
            assert lst.headers["X-Correlation-ID"] == "corr-dev"
            assert "TODO-legal" not in lst.text
            assert "legal_review_status" not in lst.text
            body = lst.json()
            assert [m["market_code"] for m in body["markets"]] == ["us"]

            us = await client.get("/api/v1/markets/us")
            assert us.status_code == 200
            assert us.json() == body["markets"][0]

            ca = await client.get("/api/v1/markets/ca")
            zz = await client.get("/api/v1/markets/zz")
            assert ca.status_code == zz.status_code == 404
            assert ca.content == zz.content
            assert ca.json() == EXPECTED_404

        # APP_ENV=prod (zero live markets: us has go_live=false, ca/in disabled)
        prod_settings = Settings(
            app_env=AppEnv.PROD,
            database_url=logins.api_url,
            redis_url=redis_url,
            markets_dir=REAL_MARKETS_DIR,
        )

        class _StubPublisher:
            async def publish(self, event: object) -> None:
                return None

        prod_app = create_app(
            prod_settings,
            container_kwargs={
                "span_exporter": InMemorySpanExporter(),
                "set_global_otel": False,
                "event_publisher": _StubPublisher(),
            },
        )
        async with (
            prod_app.router.lifespan_context(prod_app),
            AsyncClient(transport=ASGITransport(app=prod_app), base_url="http://test") as client,
        ):
            lst_prod = await client.get("/api/v1/markets")
            assert lst_prod.status_code == 200
            assert lst_prod.json() == {"markets": []}

            r_us = await client.get("/api/v1/markets/us")
            r_ca = await client.get("/api/v1/markets/ca")
            r_zz = await client.get("/api/v1/markets/zz")
            assert r_us.status_code == r_ca.status_code == r_zz.status_code == 404
            assert r_us.content == r_ca.content == r_zz.content
            assert r_us.json() == EXPECTED_404

    asyncio.run(_run())
