"""Contract tests validating live FastAPI responses against openapi-v1.yaml (T-024)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import yaml
from httpx import ASGITransport, AsyncClient
from jsonschema import Draft202012Validator, FormatChecker
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer

from options_copilot.bootstrap.api_app import create_app
from options_copilot.bootstrap.settings import Settings
from options_copilot.core.config.gate import AppEnv
from tests.integration.conftest import (
    POSTGRES_IMAGE,
    REDIS_IMAGE,
    _provision_member_logins,
    run_alembic,
    to_asyncpg_url,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENAPI_PATH = REPO_ROOT / "contracts" / "openapi-v1.yaml"
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"
SPEC_URI = "urn:options-copilot:openapi-v1"


def _response_validator(
    spec: dict[str, object], path: str, method: str, status_code: str
) -> Draft202012Validator:
    resource = Resource.from_contents(spec, default_specification=DRAFT202012)
    registry = Registry().with_resource(SPEC_URI, resource)
    escaped_path = path.replace("/", "~1")
    pointer = (
        f"{SPEC_URI}#/paths/{escaped_path}/{method}"
        f"/responses/{status_code}/content/application~1json/schema"
    )
    return Draft202012Validator(
        {"$ref": pointer},
        registry=registry,
        format_checker=FormatChecker(),
    )


def test_live_fastapi_responses_conform_to_openapi_v1() -> None:
    """AC-014: Live responses for all endpoints validate against contracts/openapi-v1.yaml."""
    spec = yaml.safe_load(OPENAPI_PATH.read_text(encoding="utf-8"))
    assert spec["openapi"] == "3.1.0"

    with (
        PostgresContainer(POSTGRES_IMAGE, driver=None) as pg,
        RedisContainer(REDIS_IMAGE) as rd,
    ):
        admin_url = to_asyncpg_url(pg.get_connection_url())
        run_alembic(admin_url, "upgrade", "head")
        logins = asyncio.run(
            _provision_member_logins(
                admin_url,
                pg.get_container_host_ip(),
                int(pg.get_exposed_port(5432)),
                pg.dbname,
            )
        )
        redis_url = f"redis://{rd.get_container_host_ip()}:{rd.get_exposed_port(6379)}/0"

        async def _run() -> None:
            dev_app = create_app(
                Settings(
                    app_env=AppEnv.DEV,
                    database_url=logins.api_url,
                    redis_url=redis_url,
                    markets_dir=REAL_MARKETS_DIR,
                ),
                container_kwargs={
                    "span_exporter": InMemorySpanExporter(),
                    "set_global_otel": False,
                },
            )
            async with (
                dev_app.router.lifespan_context(dev_app),
                AsyncClient(transport=ASGITransport(app=dev_app), base_url="http://test") as client,
            ):
                checks = [
                    ("/health/live", "/health/live", 200),
                    ("/health/ready", "/health/ready", 200),
                    ("/api/v1/markets", "/api/v1/markets", 200),
                    ("/api/v1/markets/us", "/api/v1/markets/{code}", 200),
                    ("/api/v1/markets/zz", "/api/v1/markets/{code}", 404),
                    ("/api/v1/markets/US_BAD", "/api/v1/markets/{code}", 422),
                ]
                for url, spec_path, expected_status in checks:
                    resp = await client.get(url)
                    assert resp.status_code == expected_status
                    validator = _response_validator(spec, spec_path, "get", str(expected_status))
                    validator.validate(resp.json())

        asyncio.run(_run())
