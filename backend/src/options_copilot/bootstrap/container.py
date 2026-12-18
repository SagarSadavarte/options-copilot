"""Composition root wiring concrete adapters to core ports and use cases (T-023, T-027)."""

from __future__ import annotations

import contextlib
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import structlog
from opentelemetry.sdk.metrics.export import MetricReader
from opentelemetry.sdk.trace.export import SpanExporter
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from options_copilot.adapters.cache.redis_adapter import RedisCache, RedisRateLimiter
from options_copilot.adapters.clock import SystemClock
from options_copilot.adapters.markets.ca.adapter import CaMarketDataAdapter
from options_copilot.adapters.markets.india.adapter import IndiaMarketDataAdapter
from options_copilot.adapters.markets.us.adapter import UsMarketDataAdapter
from options_copilot.adapters.markets.us.fixtures import (
    FixtureUsCorporateEventsClient,
    FixtureUsHistoricalClient,
    FixtureUsPrimaryClient,
)
from options_copilot.adapters.messaging.noop_publisher import NoopEventPublisher
from options_copilot.adapters.observability.otel import (
    ObservabilityHandle,
    configure_observability,
)
from options_copilot.adapters.persistence.audit_repo import PostgresAuditLogRepository
from options_copilot.adapters.persistence.engine import (
    create_async_db_engine,
    create_session_factory,
)
from options_copilot.adapters.persistence.market_data_repo import PostgresMarketDataRepository
from options_copilot.adapters.persistence.outbox_repo import (
    PostgresDedupeRepository,
    PostgresOutboxRepository,
)
from options_copilot.adapters.persistence.partition_repo import PostgresPartitionMaintainer
from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
from options_copilot.application.health import ReadinessCheckUseCase, ReadinessResult
from options_copilot.application.markets import GetMarketUseCase, ListMarketsUseCase
from options_copilot.application.outbox_relay import OutboxRelayService, sanitize_error
from options_copilot.application.partitions import PartitionMaintenanceUseCase
from options_copilot.bootstrap.settings import Settings
from options_copilot.core.config.gate import AppEnv, MarketGate
from options_copilot.core.config.loader import MarketProfileLoader
from options_copilot.core.config.market_profile import MarketProfileRegistry
from options_copilot.core.errors import ConfigurationError
from options_copilot.core.ports.clock import Clock
from options_copilot.core.ports.market_data import MarketDataAdapter
from options_copilot.core.ports.messaging import EventPublisher


class _SanitizedReadinessWrapper:
    """Logs sanitized internal diagnostics when readiness checks fail (T-021, B-03)."""

    def __init__(self, inner: ReadinessCheckUseCase[AsyncSqlAlchemyUnitOfWork]) -> None:
        self._inner = inner
        self._log = structlog.get_logger("options_copilot.readiness")

    async def execute(self) -> ReadinessResult:
        result = await self._inner.execute()
        if not result.ready:
            self._log.warning(
                "readiness_check_failed",
                database=result.database,
                redis=result.redis,
                market_profiles=result.market_profiles,
                partitions=result.partitions,
                live_markets=result.live_markets,
            )
        return result


@dataclass(frozen=True, slots=True)
class Container:
    """Holds initialized infrastructure resources and wired application use cases."""

    settings: Settings
    clock: Clock
    registry: MarketProfileRegistry
    gate: MarketGate
    market_adapters: Mapping[str, MarketDataAdapter]
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis_client: Redis
    cache: RedisCache
    rate_limiter: RedisRateLimiter
    observability: ObservabilityHandle
    list_markets: ListMarketsUseCase
    get_market: GetMarketUseCase
    readiness_check: Any
    partition_maintenance: PartitionMaintenanceUseCase[AsyncSqlAlchemyUnitOfWork]
    outbox_relay: OutboxRelayService[AsyncSqlAlchemyUnitOfWork]

    def make_uow(self) -> AsyncSqlAlchemyUnitOfWork:
        return AsyncSqlAlchemyUnitOfWork(self.session_factory)

    def make_dedupe_repo(self, session: AsyncSession) -> PostgresDedupeRepository:
        return PostgresDedupeRepository(session)

    async def shutdown(self) -> None:
        """Best-effort disposal of DB, Redis, and OpenTelemetry resources (OP-01)."""
        log = structlog.get_logger("options_copilot.container")
        try:
            await self.engine.dispose()
        except Exception as exc:
            log.warning(
                "container_shutdown_error",
                resource="database_engine",
                error=sanitize_error(f"{type(exc).__name__}: {exc}"),
            )
        try:
            await self.redis_client.aclose()
        except Exception as exc:
            log.warning(
                "container_shutdown_error",
                resource="redis_client",
                error=sanitize_error(f"{type(exc).__name__}: {exc}"),
            )
        try:
            self.observability.shutdown()
        except Exception as exc:
            log.warning(
                "container_shutdown_error",
                resource="observability",
                error=sanitize_error(f"{type(exc).__name__}: {exc}"),
            )


def _unwind_partial_build(
    *,
    engine: AsyncEngine | None,
    observability: ObservabilityHandle | None,
) -> None:
    if observability is not None:
        with contextlib.suppress(Exception):
            observability.shutdown()
    if engine is not None:
        with contextlib.suppress(Exception):
            engine.sync_engine.dispose()


def build_container(
    settings: Settings,
    *,
    clock: Clock | None = None,
    market_adapters: Mapping[str, MarketDataAdapter] | None = None,
    event_publisher: EventPublisher | None = None,
    span_exporter: SpanExporter | None = None,
    metric_reader: MetricReader | None = None,
    set_global_otel: bool = False,
    fastapi_app: Any | None = None,
    instrument_sqlalchemy: bool = True,
    instrument_redis: bool = True,
) -> Container:
    """Load market profiles, initialize dependencies, and wire all use cases."""
    if settings.app_env is AppEnv.PROD and (
        event_publisher is None or isinstance(event_publisher, NoopEventPublisher)
    ):
        raise ConfigurationError(
            "NoopEventPublisher is not permitted when APP_ENV=prod; "
            "configure a real EventPublisher."
        )
    registry = MarketProfileLoader.load_all(settings.markets_dir)
    resolved_clock: Clock = clock if clock is not None else SystemClock()
    gate = MarketGate(registry, app_env=settings.app_env, clock=resolved_clock)

    default_adapters: list[MarketDataAdapter] = [
        UsMarketDataAdapter(
            primary_client=FixtureUsPrimaryClient(),
            historical_client=FixtureUsHistoricalClient(),
            corporate_events_client=FixtureUsCorporateEventsClient(),
        ),
        CaMarketDataAdapter(),
        IndiaMarketDataAdapter(),
    ]
    adapter_map: dict[str, MarketDataAdapter] = {a.market_code: a for a in default_adapters}
    if market_adapters:
        adapter_map.update(market_adapters)

    engine: AsyncEngine | None = None
    observability: ObservabilityHandle | None = None
    try:
        engine = create_async_db_engine(
            settings.database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
        )
        session_factory = create_session_factory(engine)
        redis_client = Redis.from_url(settings.redis_url)
        cache = RedisCache(redis_client, key_prefix=settings.redis_key_prefix)
        rate_limiter = RedisRateLimiter(
            redis_client, resolved_clock, key_prefix=settings.redis_key_prefix
        )

        observability = configure_observability(
            service_name=settings.service_name,
            service_version=settings.app_version,
            app_env=settings.app_env.value,
            otlp_endpoint=settings.otlp_endpoint,
            span_exporter=span_exporter,
            metric_reader=metric_reader,
            set_global_providers=set_global_otel,
            fastapi_app=fastapi_app,
            sqlalchemy_engine=engine if instrument_sqlalchemy else None,
            instrument_redis=instrument_redis,
        )
    except BaseException:
        _unwind_partial_build(engine=engine, observability=observability)
        raise

    def _uow_factory() -> AsyncSqlAlchemyUnitOfWork:
        return AsyncSqlAlchemyUnitOfWork(session_factory)

    def _outbox_repo_factory(uow: AsyncSqlAlchemyUnitOfWork) -> PostgresOutboxRepository:
        return PostgresOutboxRepository(
            uow.session,
            lock_timeout_ms=settings.lock_timeout_ms,
            statement_timeout_ms=settings.statement_timeout_ms,
            idle_in_transaction_session_timeout_ms=settings.idle_in_transaction_session_timeout_ms,
            publish_timeout_ms=settings.publish_timeout_ms,
            lease_duration_ms=settings.lease_duration_ms,
        )

    readiness_log = structlog.get_logger("options_copilot.readiness")

    def _on_readiness_error(dependency: str, exc: Exception) -> None:
        readiness_log.warning(
            "readiness_dependency_error",
            dependency=dependency,
            error_type=type(exc).__name__,
            error=sanitize_error(str(exc)),
        )

    readiness_inner = ReadinessCheckUseCase(
        uow_factory=_uow_factory,
        market_data_repo_factory=lambda uow: PostgresMarketDataRepository(uow.session),
        partition_maintainer_factory=lambda uow: PostgresPartitionMaintainer(uow.session),
        cache=cache,
        gate=gate,
        clock=resolved_clock,
        profiles_loaded=len(registry) > 0,
        min_future_partitions=settings.min_future_partitions,
        on_check_error=_on_readiness_error,
    )

    otel_metrics = observability.metrics

    def _on_outbox_metric(name: str, value: float) -> None:
        if name == "claimed":
            otel_metrics.outbox_events_claimed.add(int(value))
        elif name == "published":
            otel_metrics.outbox_events_published.add(int(value))
        elif name == "retried":
            otel_metrics.outbox_events_retried.add(int(value))
        elif name == "dead_lettered":
            otel_metrics.outbox_events_dead_lettered.add(int(value))
        elif name == "dead_letter_audit_failure":
            otel_metrics.outbox_dead_letter_audit_failures.add(int(value))
        elif name == "outbox.publish.skipped_lease_budget":
            otel_metrics.outbox_publish_skipped_lease_budget.add(int(value))
        elif name == "lag_seconds":
            otel_metrics.outbox_lag_seconds.record(float(value))

    def _on_partition_count(table_name: str, count: int) -> None:
        otel_metrics.partitions_future_months.set(count, {"table": table_name})

    publisher: EventPublisher = (
        event_publisher if event_publisher is not None else NoopEventPublisher()
    )
    outbox_relay = OutboxRelayService(
        uow_factory=_uow_factory,
        outbox_repo_factory=_outbox_repo_factory,
        audit_repo_factory=lambda uow: PostgresAuditLogRepository(uow.session),
        publisher=publisher,
        clock=resolved_clock,
        batch_size=settings.outbox_batch_size,
        claim_batch_size=settings.outbox_claim_batch_size,
        max_attempts=settings.outbox_max_attempts,
        publish_timeout_seconds=settings.publish_timeout_seconds,
        lock_timeout_seconds=settings.lock_timeout_seconds,
        idle_in_transaction_session_timeout_seconds=(
            settings.idle_in_transaction_session_timeout_seconds
        ),
        lease_duration_seconds=settings.lease_duration_seconds,
        outbox_lease_safety_margin_seconds=settings.outbox_lease_safety_margin_seconds,
        on_metric=_on_outbox_metric,
    )

    return Container(
        settings=settings,
        clock=resolved_clock,
        registry=registry,
        gate=gate,
        market_adapters=MappingProxyType(adapter_map),
        engine=engine,
        session_factory=session_factory,
        redis_client=redis_client,
        cache=cache,
        rate_limiter=rate_limiter,
        observability=observability,
        list_markets=ListMarketsUseCase(gate),
        get_market=GetMarketUseCase(gate),
        readiness_check=_SanitizedReadinessWrapper(readiness_inner),
        partition_maintenance=PartitionMaintenanceUseCase(
            uow_factory=_uow_factory,
            maintainer_factory=lambda uow: PostgresPartitionMaintainer(uow.session),
            clock=resolved_clock,
            months_ahead=settings.partition_months_ahead,
            on_partition_count=_on_partition_count,
        ),
        outbox_relay=outbox_relay,
    )
