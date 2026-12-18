"""OpenTelemetry SDK setup, metrics helpers, and redacted structlog JSON logging (T-019)."""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Any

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


@dataclass(frozen=True, slots=True)
class ObservabilityHandle:
    """Active OpenTelemetry providers and metric instruments returned by setup."""

    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    metrics: PlatformMetrics

    def shutdown(self) -> None:
        self.tracer_provider.shutdown()
        self.meter_provider.shutdown()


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
) -> None:
    if fastapi_app is not None:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(fastapi_app)
    if sqlalchemy_engine is not None:
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

        SQLAlchemyInstrumentor().instrument(engine=sqlalchemy_engine)
    if instrument_redis:
        from opentelemetry.instrumentation.redis import RedisInstrumentor

        RedisInstrumentor().instrument()


def configure_observability(
    *,
    service_name: str,
    service_version: str,
    app_env: str,
    otlp_endpoint: str | None = None,
    span_exporter: SpanExporter | None = None,
    metric_reader: MetricReader | None = None,
    set_global_providers: bool = True,
    fastapi_app: Any | None = None,
    sqlalchemy_engine: Any | None = None,
    instrument_redis: bool = False,
    logger_factory: Any | None = None,
) -> ObservabilityHandle:
    """Configure OTel tracing/metrics and redacted structlog JSON logging.

    In tests, pass ``span_exporter=InMemorySpanExporter()`` and omit ``otlp_endpoint``
    so zero network OTLP calls are attempted.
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
        trace.set_tracer_provider(tracer_provider)
        metrics.set_meter_provider(meter_provider)

    _apply_auto_instrumentation(
        fastapi_app=fastapi_app,
        sqlalchemy_engine=sqlalchemy_engine,
        instrument_redis=instrument_redis,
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
    )
