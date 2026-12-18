"""Unit tests for Settings validation, bootstrap startup, and no hardcoded secrets (T-023)."""

from __future__ import annotations

import asyncio
import inspect
from pathlib import Path

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import ValidationError

from options_copilot.bootstrap import settings as settings_module
from options_copilot.bootstrap.api_app import create_app
from options_copilot.bootstrap.settings import Settings, seconds_to_ms
from options_copilot.core.errors import MarketProfileValidationError

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"
DUMMY_DB = "postgresql+asyncpg://user@localhost:5432/app"
DUMMY_REDIS = "redis://localhost:6379/0"


def test_default_timeouts_satisfy_ordering_invariant() -> None:
    cfg = Settings(database_url=DUMMY_DB, redis_url=DUMMY_REDIS, markets_dir=REAL_MARKETS_DIR)
    assert cfg.publish_timeout_seconds == 5.0
    assert cfg.lock_timeout_seconds == 10.0
    assert cfg.idle_in_transaction_session_timeout_seconds == 15.0
    assert cfg.lease_duration_seconds == 30.0
    assert cfg.outbox_lease_safety_margin_seconds == 2.0
    assert (
        cfg.publish_timeout_seconds
        < cfg.lock_timeout_seconds
        < cfg.idle_in_transaction_session_timeout_seconds
    )


def test_invalid_timeout_ordering_raises_validation_error() -> None:
    with pytest.raises(ValidationError, match="publish_timeout"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=10.0,
            lock_timeout_seconds=10.0,
            idle_in_transaction_session_timeout_seconds=15.0,
        )
    with pytest.raises(ValidationError, match="lock_timeout"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=5.0,
            lock_timeout_seconds=15.0,
            idle_in_transaction_session_timeout_seconds=15.0,
        )
    with pytest.raises(ValidationError, match="positive"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=0.0,
            lock_timeout_seconds=10.0,
            idle_in_transaction_session_timeout_seconds=15.0,
        )


def test_outbox_safety_margin_validation_uses_exact_milliseconds() -> None:
    cfg = Settings(
        database_url=DUMMY_DB,
        redis_url=DUMMY_REDIS,
        lease_duration_seconds=30.0,
        publish_timeout_seconds=5.0,
        outbox_lease_safety_margin_seconds=2.0,
    )
    assert cfg.outbox_lease_safety_margin_ms == 2000

    with pytest.raises(ValidationError, match="safety_margin"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            outbox_lease_safety_margin_seconds=-0.1,
        )
    with pytest.raises(ValidationError, match="safety_margin"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=20.0,
            lock_timeout_seconds=22.0,
            idle_in_transaction_session_timeout_seconds=30.0,
            outbox_lease_safety_margin_seconds=10.0,
            lease_duration_seconds=30.0,
        )


def test_millisecond_timeout_precision_and_statement_timeout_validation() -> None:
    cfg = Settings(
        database_url=DUMMY_DB,
        redis_url=DUMMY_REDIS,
        publish_timeout_seconds=5.0,
        lock_timeout_seconds=5.5,
        statement_timeout_seconds=5.25,
        idle_in_transaction_session_timeout_seconds=6.0,
    )
    assert cfg.publish_timeout_ms == 5000
    assert cfg.lock_timeout_ms == 5500
    assert cfg.statement_timeout_ms == 5250
    assert cfg.idle_in_transaction_session_timeout_ms == 6000
    assert seconds_to_ms(0.001) == 1

    # Sub-millisecond remainder rejected (no ambiguous float rounding).
    with pytest.raises(ValidationError, match="millisecond"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=5.0,
            lock_timeout_seconds=5.0001,
            idle_in_transaction_session_timeout_seconds=15.0,
        )

    # Non-finite values rejected.
    with pytest.raises(ValidationError):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=float("nan"),
        )
    with pytest.raises(ValidationError):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            lock_timeout_seconds=float("inf"),
        )

    # statement_timeout must be strictly less than idle_in_transaction_session_timeout.
    with pytest.raises(ValidationError, match="statement_timeout"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=5.0,
            lock_timeout_seconds=10.0,
            statement_timeout_seconds=15.0,
            idle_in_transaction_session_timeout_seconds=15.0,
        )


def test_no_hardcoded_secrets_or_default_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("DATABASE_URL", "REDIS_URL"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(ValidationError):
        Settings()  # type: ignore[call-arg]

    source = inspect.getsource(settings_module)
    for forbidden in ("postgres:postgres", "password=", "pwd=", "secret=", "localhost:5432"):
        assert forbidden not in source.lower()


def test_invalid_app_env_raises_validation_error() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url=DUMMY_DB, redis_url=DUMMY_REDIS, app_env="production")  # type: ignore[arg-type]


def test_create_app_aborts_startup_on_invalid_markets_dir(tmp_path: Path) -> None:
    missing_dir = tmp_path / "does_not_exist"
    cfg = Settings(database_url=DUMMY_DB, redis_url=DUMMY_REDIS, markets_dir=missing_dir)
    app = create_app(
        cfg,
        container_kwargs={"span_exporter": InMemorySpanExporter(), "set_global_otel": False},
    )

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            pass

    with pytest.raises(MarketProfileValidationError):
        asyncio.run(_run())


def test_container_shutdown_is_best_effort_on_fault() -> None:
    import dataclasses

    from options_copilot.bootstrap.container import build_container

    cfg = Settings(database_url=DUMMY_DB, redis_url=DUMMY_REDIS, markets_dir=REAL_MARKETS_DIR)
    container = build_container(
        cfg,
        span_exporter=InMemorySpanExporter(),
        set_global_otel=False,
        instrument_sqlalchemy=False,
        instrument_redis=False,
    )
    closed = {"redis": False, "otel": False}
    orig_engine = container.engine
    orig_redis = container.redis_client
    orig_otel = container.observability

    class _FailingEngine:
        async def dispose(self) -> None:
            raise RuntimeError("dispose failed")

    class _TrackingRedis:
        async def aclose(self) -> None:
            closed["redis"] = True
            await orig_redis.aclose()

    class _TrackingOtel:
        def shutdown(self) -> None:
            closed["otel"] = True
            orig_otel.shutdown()

    faulty = dataclasses.replace(
        container,
        engine=_FailingEngine(),  # type: ignore[arg-type]
        redis_client=_TrackingRedis(),  # type: ignore[arg-type]
        observability=_TrackingOtel(),  # type: ignore[arg-type]
    )

    async def _run() -> None:
        try:
            await faulty.shutdown()
        finally:
            await orig_engine.dispose()

    asyncio.run(_run())
    assert closed == {"redis": True, "otel": True}


def test_lease_duration_and_claim_batch_size_validation() -> None:
    cfg = Settings(database_url=DUMMY_DB, redis_url=DUMMY_REDIS, markets_dir=REAL_MARKETS_DIR)
    assert cfg.lease_duration_seconds == 30.0
    assert cfg.lease_duration_ms == 30_000
    assert cfg.outbox_claim_batch_size is None

    # Valid explicit claim batch size: 5 * 5000ms = 25000ms < 30000ms.
    ok = Settings(
        database_url=DUMMY_DB,
        redis_url=DUMMY_REDIS,
        lease_duration_seconds=30.0,
        publish_timeout_seconds=5.0,
        outbox_claim_batch_size=5,
    )
    assert ok.outbox_claim_batch_size == 5

    # publish_timeout_ms must be strictly less than lease_duration_ms.
    with pytest.raises(ValidationError, match="lease_duration"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=5.0,
            lease_duration_seconds=5.0,
        )

    # Explicit outbox_claim_batch_size * publish_timeout_ms must be < lease_duration_ms.
    with pytest.raises(ValidationError, match="outbox_claim_batch_size"):
        Settings(
            database_url=DUMMY_DB,
            redis_url=DUMMY_REDIS,
            publish_timeout_seconds=5.0,
            lease_duration_seconds=30.0,
            outbox_claim_batch_size=6,
        )


def test_prod_rejects_missing_or_noop_event_publisher() -> None:
    from options_copilot.adapters.messaging.noop_publisher import NoopEventPublisher
    from options_copilot.bootstrap.container import build_container
    from options_copilot.core.config.gate import AppEnv
    from options_copilot.core.errors import ConfigurationError

    prod_cfg = Settings(
        app_env=AppEnv.PROD,
        database_url=DUMMY_DB,
        redis_url=DUMMY_REDIS,
        markets_dir=REAL_MARKETS_DIR,
    )
    with pytest.raises(ConfigurationError, match="NoopEventPublisher"):
        build_container(
            prod_cfg,
            span_exporter=InMemorySpanExporter(),
            set_global_otel=False,
            instrument_sqlalchemy=False,
            instrument_redis=False,
        )
    with pytest.raises(ConfigurationError, match="NoopEventPublisher"):
        build_container(
            prod_cfg,
            event_publisher=NoopEventPublisher(),
            span_exporter=InMemorySpanExporter(),
            set_global_otel=False,
            instrument_sqlalchemy=False,
            instrument_redis=False,
        )
