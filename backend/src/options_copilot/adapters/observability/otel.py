"""OpenTelemetry SDK setup, metrics helpers, and redacted structlog JSON logging (T-019, T-027)."""

from __future__ import annotations

import threading
from collections.abc import Mapping, MutableMapping
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import Any
from weakref import WeakSet

import structlog
from opentelemetry import metrics, trace
from opentelemetry.metrics import Counter, Histogram, Meter, _Gauge
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter

REDACTED = "[REDACTED]"

SENSITIVE_KEYS: frozenset[str] = frozenset(
    {"authorization", "password", "api_key", "token", "secret"}
)
_SENSITIVE_SUFFIXES: tuple[str, ...] = ("_token", "_secret", "_password", "_api_key")

_correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)

_otel_lock = threading.Lock()
_global_providers_initialized = False
_instrumented_engines: WeakSet[Any] = WeakSet()
_redis_instrument_refcount = 0


def set_correlation_id(correlation_id: str | None) -> Token[str | None]:
    """Bind a correlation ID into the current async/thread context."""
    return _correlation_id_var.set(correlation_id)


def reset_correlation_id(token: Token[str | None]) -> None:
    """Restore the previous correlation ID using the token from ``set_correlation_id``."""
    _correlation_id_var.reset(token)


def get_correlation_id() -> str | None:
    """Return the active correlation ID, if any."""
    return _correlation_id_var.get()


def _is_sensitive_key(key: object) -> bool:
    normalized = str(key).lower().replace("-", "_")
    return normalized in SENSITIVE_KEYS or normalized.endswith(_SENSITIVE_SUFFIXES)


def _redact_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return redact_sensitive_fields(value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    return value


def redact_sensitive_fields(data: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of ``data`` with sensitive keys redacted (case-insensitive, recursive)."""
    result: dict[str, Any] = {}
    for key, value in data.items():
        if _is_sensitive_key(key):
            result[key] = REDACTED
        else:
            result[key] = _redact_value(value)
    return result


@dataclass(frozen=True, slots=True)
class PlatformMetrics:
    """Key platform OpenTelemetry metric instruments (design.md §12)."""

    http_server_duration: Histogram
    outbox_events_claimed: Counter
    outbox_events_published: Counter
    outbox_events_retried: Counter
    outbox_events_dead_lettered: Counter
    outbox_dead_letter_audit_failures: Counter
    outbox_publish_skipped_lease_budget: Counter
    outbox_lag_seconds: Histogram
    partitions_future_months: _Gauge


def create_platform_metrics(meter: Meter) -> PlatformMetrics:
    """Create the canonical M00a platform metric instruments on ``meter``."""
    return PlatformMetrics(
        http_server_duration=meter.create_histogram(
            name="http.server.duration",
            unit="s",
            description="HTTP server request duration per route and status.",
        ),
        outbox_events_claimed=meter.create_counter(
            name="outbox.events.claimed",
            description="Outbox events claimed by the relay.",
        ),
        outbox_events_published=meter.create_counter(
            name="outbox.events.published",
            description="Outbox events successfully published.",
        ),
        outbox_events_retried=meter.create_counter(
            name="outbox.events.retried",
            description="Outbox events scheduled for retry.",
        ),
        outbox_events_dead_lettered=meter.create_counter(
            name="outbox.events.dead_lettered",
            description="Outbox events moved to DEAD_LETTER.",
        ),
        outbox_dead_letter_audit_failures=meter.create_counter(
            name="outbox.dead_letter.audit_failures",
            description="Atomic OUTBOX_DEAD_LETTER audit insert failures.",
        ),
        outbox_publish_skipped_lease_budget=meter.create_counter(
            name="outbox.publish.skipped_lease_budget",
            description=(
                "Claimed outbox events skipped before publish due to insufficient lease budget."
            ),
        ),
        outbox_lag_seconds=meter.create_histogram(
            name="outbox.lag_seconds",
            unit="s",
            description="Elapsed time between occurred_at_utc and publish.",
        ),
        partitions_future_months=meter.create_gauge(
            name="partitions.future_months",
            description="Count of pre-created future monthly partitions per table.",
        ),
    )


def instrument_fastapi_app(
    app: Any,
    *,
    tracer_provider: TracerProvider | None = None,
    meter_provider: MeterProvider | None = None,
) -> None:
    """Instrument a FastAPI app once before lifespan starts (no duplicate middleware)."""
    if getattr(app.state, "_otel_instrumented", False):
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    kwargs: dict[str, Any] = {}
    if tracer_provider is not None:
        kwargs["tracer_provider"] = tracer_provider
    if meter_provider is not None:
        kwargs["meter_provider"] = meter_provider
    FastAPIInstrumentor.instrument_app(app, **kwargs)
    app.state._otel_instrumented = True


@dataclass(slots=True)
class ObservabilityHandle:
    """Active OpenTelemetry providers, metrics, and owned instrumentation registrations."""

    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    metrics: PlatformMetrics
    _owned_sync_engine: Any | None = field(default=None, repr=False)
    _owns_redis_instrument: bool = field(default=False, repr=False)
    _closed: bool = field(default=False, repr=False)

    def shutdown(self) -> None:
        """Best-effort uninstrument owned registrations and shut down providers."""
        if self._closed:
            return
        self._closed = True
        log = structlog.get_logger("options_copilot.observability")

        if self._owned_sync_engine is not None:
            target = self._owned_sync_engine
            self._owned_sync_engine = None
            with _otel_lock:
                if target in _instrumented_engines:
                    try:
                        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

                        SQLAlchemyInstrumentor().uninstrument(engine=target)
                    except Exception as exc:
                        log.warning("otel_sqlalchemy_uninstrument_error", error=type(exc).__name__)
                    finally:
                        _instrumented_engines.discard(target)

        if self._owns_redis_instrument:
            self._owns_redis_instrument = False
            global _redis_instrument_refcount
            with _otel_lock:
                if _redis_instrument_refcount > 0:
                    _redis_instrument_refcount -= 1
                    if _redis_instrument_refcount == 0:
                        try:
                            from opentelemetry.instrumentation.redis import RedisInstrumentor

                            RedisInstrumentor().uninstrument()
                        except Exception as exc:
                            log.warning("otel_redis_uninstrument_error", error=type(exc).__name__)

        for label, provider in (
            ("tracer_provider", self.tracer_provider),
            ("meter_provider", self.meter_provider),
        ):
            try:
                provider.shutdown()
            except Exception as exc:
                log.warning(
                    "otel_provider_shutdown_error", provider=label, error=type(exc).__name__
                )


def _make_context_processor(service_name: str, app_env: str) -> Any:
    def _inject(
        _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
    ) -> MutableMapping[str, Any]:
        span = trace.get_current_span()
        ctx = span.get_span_context() if span is not None else None
        if ctx is not None and ctx.is_valid:
            event_dict["trace_id"] = f"{ctx.trace_id:032x}"
            event_dict["span_id"] = f"{ctx.span_id:016x}"
        else:
            event_dict.setdefault("trace_id", None)
            event_dict.setdefault("span_id", None)

        event_dict["correlation_id"] = event_dict.get("correlation_id") or get_correlation_id()
        event_dict["service"] = service_name
        event_dict["env"] = app_env
        return event_dict

    return _inject


def _redact_processor(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    return redact_sensitive_fields(event_dict)


def _apply_auto_instrumentation(
    *,
    fastapi_app: Any | None,
    sqlalchemy_engine: Any | None,
    instrument_redis: bool,
    tracer_provider: TracerProvider,
    meter_provider: MeterProvider,
) -> tuple[Any | None, bool]:
    owned_sync_engine: Any | None = None
    owns_redis = False

    if fastapi_app is not None:
        instrument_fastapi_app(
            fastapi_app,
            tracer_provider=tracer_provider,
            meter_provider=meter_provider,
        )

    if sqlalchemy_engine is not None:
        target = getattr(sqlalchemy_engine, "sync_engine", sqlalchemy_engine)
        with _otel_lock:
            if target not in _instrumented_engines:
                from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

                SQLAlchemyInstrumentor().instrument(
                    engine=target,
                    tracer_provider=tracer_provider,
                )
                _instrumented_engines.add(target)
                owned_sync_engine = target

    if instrument_redis:
        global _redis_instrument_refcount
        with _otel_lock:
            if _redis_instrument_refcount == 0:
                from opentelemetry.instrumentation.redis import RedisInstrumentor

                RedisInstrumentor().instrument(tracer_provider=tracer_provider)
            _redis_instrument_refcount += 1
            owns_redis = True

    return owned_sync_engine, owns_redis


def configure_observability(
    *,
    service_name: str,
    service_version: str,
    app_env: str,
    otlp_endpoint: str | None = None,
    span_exporter: SpanExporter | None = None,
    metric_reader: MetricReader | None = None,
    set_global_providers: bool = False,
    fastapi_app: Any | None = None,
    sqlalchemy_engine: Any | None = None,
    instrument_redis: bool = False,
    logger_factory: Any | None = None,
) -> ObservabilityHandle:
    """Configure OTel tracing/metrics and redacted structlog JSON logging.

    OTLP exporters are lazily imported and attached ONLY when ``otlp_endpoint`` is non-empty
    and no test ``span_exporter`` / ``metric_reader`` is supplied (zero network calls otherwise).
    Global provider registration is guarded so it happens at most once per process.
    """
    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": service_version,
            "deployment.environment": app_env,
        }
    )

    tracer_provider = TracerProvider(resource=resource)
    if span_exporter is not None:
        tracer_provider.add_span_processor(SimpleSpanProcessor(span_exporter))
    elif otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

        tracer_provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint))
        )

    readers: list[MetricReader] = []
    if metric_reader is not None:
        readers.append(metric_reader)
    elif otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter

        readers.append(PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=otlp_endpoint)))

    meter_provider = MeterProvider(resource=resource, metric_readers=readers)

    if set_global_providers:
        global _global_providers_initialized
        with _otel_lock:
            if not _global_providers_initialized:
                trace.set_tracer_provider(tracer_provider)
                metrics.set_meter_provider(meter_provider)
                _global_providers_initialized = True

    owned_sync_engine, owns_redis = _apply_auto_instrumentation(
        fastapi_app=fastapi_app,
        sqlalchemy_engine=sqlalchemy_engine,
        instrument_redis=instrument_redis,
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _make_context_processor(service_name, app_env),
            _redact_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.BoundLogger,
        context_class=dict,
        logger_factory=logger_factory or structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )

    meter = meter_provider.get_meter(service_name, service_version)
    return ObservabilityHandle(
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
        metrics=create_platform_metrics(meter),
        _owned_sync_engine=owned_sync_engine,
        _owns_redis_instrument=owns_redis,
    )
