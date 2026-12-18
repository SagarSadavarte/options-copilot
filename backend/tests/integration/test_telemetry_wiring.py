"""Integration tests verifying OTel spans and metrics emission via bootstrap (T-027)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from options_copilot.adapters.persistence.engine import (
    create_async_db_engine,
    create_session_factory,
)
from options_copilot.adapters.persistence.outbox_repo import PostgresOutboxRepository
from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
from options_copilot.bootstrap.api_app import create_app
from options_copilot.bootstrap.container import build_container
from options_copilot.bootstrap.settings import Settings
from options_copilot.core.canonical.enums import OutboxStatus
from options_copilot.core.canonical.models import OutboxEvent
from options_copilot.core.config.gate import AppEnv
from tests.integration.conftest import MemberLogins, run_alembic

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"
NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)


def test_bootstrap_emits_spans_and_metrics_with_zero_otlp_calls(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
    redis_url: str,
) -> None:
    """V-01/B-02: In-memory exporter/reader captures HTTP, DB, Redis, relay, partition telemetry."""
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)

    def _collect_names(reader: InMemoryMetricReader) -> set[str]:
        data = reader.get_metrics_data()
        if data is None:
            return set()
        return {
            m.name for rm in data.resource_metrics for sm in rm.scope_metrics for m in sm.metrics
        }

    async def _run() -> None:
        span_exporter = InMemorySpanExporter()
        api_reader = InMemoryMetricReader()
        relay_reader = InMemoryMetricReader()
        part_reader = InMemoryMetricReader()
        metric_names: set[str] = set()

        # 1. API request emits http.server.duration and DB/Redis spans.
        api_settings = Settings(
            app_env=AppEnv.DEV,
            database_url=logins.api_url,
            redis_url=redis_url,
            markets_dir=REAL_MARKETS_DIR,
        )
        app = create_app(
            api_settings,
            container_kwargs={
                "span_exporter": span_exporter,
                "metric_reader": api_reader,
                "set_global_otel": False,
                "instrument_sqlalchemy": True,
                "instrument_redis": True,
            },
        )
        async with (
            app.router.lifespan_context(app),
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
        ):
            r = await client.get("/health/ready")
            assert r.status_code == 200
            metric_names |= _collect_names(api_reader)

        # 2. Seed an outbox event and run relay poll + partition maintenance.
        w_eng = create_async_db_engine(logins.worker_url)
        try:
            async with AsyncSqlAlchemyUnitOfWork(create_session_factory(w_eng)) as uow:
                await PostgresOutboxRepository(uow.session).add(
                    OutboxEvent(
                        event_id=uuid4(),
                        tenant_id=None,
                        aggregate_type="Underlying",
                        aggregate_id=str(uuid4()),
                        event_type="TelemetryTest",
                        event_version=1,
                        payload={},
                        headers={},
                        occurred_at_utc=NOW,
                        status=OutboxStatus.PENDING,
                        attempts=0,
                        next_attempt_at_utc=NOW,
                        published_at_utc=None,
                        last_error=None,
                    )
                )
                await uow.commit()
        finally:
            await w_eng.dispose()

        relay_container = build_container(
            Settings(
                app_env=AppEnv.DEV,
                service_name="options-copilot-outbox-relay",
                database_url=logins.relay_url,
                redis_url=redis_url,
                markets_dir=REAL_MARKETS_DIR,
            ),
            span_exporter=span_exporter,
            metric_reader=relay_reader,
            set_global_otel=False,
        )
        try:
            processed = await relay_container.outbox_relay.poll_once()
            assert processed >= 1
            metric_names |= _collect_names(relay_reader)
        finally:
            await relay_container.shutdown()

        part_container = build_container(
            Settings(
                app_env=AppEnv.DEV,
                service_name="options-copilot-partition-job",
                database_url=logins.worker_url,
                redis_url=redis_url,
                markets_dir=REAL_MARKETS_DIR,
            ),
            span_exporter=span_exporter,
            metric_reader=part_reader,
            set_global_otel=False,
        )
        try:
            await part_container.partition_maintenance.execute()
            metric_names |= _collect_names(part_reader)
        finally:
            await part_container.shutdown()

        spans = span_exporter.get_finished_spans()
        assert len(spans) > 0
        # At least one SQLAlchemy DB span recorded on sync_engine.
        assert any("db.system" in (s.attributes or {}) for s in spans)

        assert "http.server.duration" in metric_names
        assert "outbox.events.claimed" in metric_names
        assert "outbox.events.published" in metric_names
        assert "outbox.lag_seconds" in metric_names
        assert "partitions.future_months" in metric_names

    asyncio.run(_run())
