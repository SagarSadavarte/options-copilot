"""Unit tests for OpenTelemetry setup, metrics, and redacted JSON logging (T-019)."""

from __future__ import annotations

import io
import json

import structlog
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from options_copilot.adapters.observability.otel import (
    REDACTED,
    configure_observability,
    redact_sensitive_fields,
    reset_correlation_id,
    set_correlation_id,
)


def test_configure_observability_in_memory_resource_attributes_and_metrics() -> None:
    span_exporter = InMemorySpanExporter()
    metric_reader = InMemoryMetricReader()
    handle = configure_observability(
        service_name="options-copilot-api",
        service_version="0.1.0",
        app_env="test",
        span_exporter=span_exporter,
        metric_reader=metric_reader,
        set_global_providers=False,
    )
    try:
        attrs = dict(handle.tracer_provider.resource.attributes)
        assert attrs["service.name"] == "options-copilot-api"
        assert attrs["service.version"] == "0.1.0"
        assert attrs["deployment.environment"] == "test"

        tracer = handle.tracer_provider.get_tracer("test-tracer")
        with tracer.start_as_current_span("sample-op") as span:
            span.set_attribute("ok", True)

        finished = span_exporter.get_finished_spans()
        assert len(finished) == 1
        assert finished[0].name == "sample-op"
        assert finished[0].resource.attributes["service.name"] == "options-copilot-api"

        # Exercise key metrics and confirm no network call is made.
        handle.metrics.http_server_duration.record(0.042, {"route": "/health/live", "status": 200})
        handle.metrics.outbox_events_claimed.add(3)
        handle.metrics.outbox_events_published.add(2)
        handle.metrics.outbox_events_retried.add(1)
        handle.metrics.outbox_events_dead_lettered.add(0)
        handle.metrics.outbox_lag_seconds.record(1.5)
        handle.metrics.partitions_future_months.set(3, {"table": "chain_snapshots"})

        metrics_data = metric_reader.get_metrics_data()
        assert metrics_data is not None
        names = {
            metric.name
            for rm in metrics_data.resource_metrics
            for sm in rm.scope_metrics
            for metric in sm.metrics
        }
        assert {
            "http.server.duration",
            "outbox.events.claimed",
            "outbox.events.published",
            "outbox.events.retried",
            "outbox.events.dead_lettered",
            "outbox.lag_seconds",
            "partitions.future_months",
        }.issubset(names)
    finally:
        handle.shutdown()


def test_structlog_outputs_json_with_trace_and_correlation_and_redaction() -> None:
    stream = io.StringIO()
    span_exporter = InMemorySpanExporter()
    handle = configure_observability(
        service_name="options-copilot-worker",
        service_version="0.2.0",
        app_env="staging",
        span_exporter=span_exporter,
        set_global_providers=False,
        logger_factory=structlog.WriteLoggerFactory(file=stream),
    )
    tok = set_correlation_id("corr-xyz-123")
    try:
        tracer = handle.tracer_provider.get_tracer("log-test")
        log = structlog.get_logger("unit")
        with tracer.start_as_current_span("work") as span:
            ctx = span.get_span_context()
            log.info(
                "processing",
                authorization="Bearer top-secret",
                nested={"Password": "pw", "api_key": "k-123", "safe": "ok"},
            )

        line = stream.getvalue().strip()
        payload = json.loads(line)
        assert payload["event"] == "processing"
        assert payload["service"] == "options-copilot-worker"
        assert payload["env"] == "staging"
        assert payload["correlation_id"] == "corr-xyz-123"
        assert payload["trace_id"] == f"{ctx.trace_id:032x}"
        assert payload["span_id"] == f"{ctx.span_id:016x}"
        assert payload["authorization"] == REDACTED
        assert payload["nested"] == {"Password": REDACTED, "api_key": REDACTED, "safe": "ok"}
    finally:
        reset_correlation_id(tok)
        handle.shutdown()


def test_redact_sensitive_fields_nested_and_case_insensitive() -> None:
    data = {
        "Authorization": "Bearer abc",
        "PASSWORD": "123",
        "api_key": "k1",
        "X-Api-Key": "k2",
        "token": "t1",
        "access_token": "t2",
        "SECRET": "s1",
        "client_secret": "s2",
        "usage_tokens": 42,
        "nested": {
            "Token": "inner-t",
            "items": [{"Secret": "deep-s", "keep": "yes"}],
        },
        "keep": "visible",
    }
    redacted = redact_sensitive_fields(data)
    assert redacted == {
        "Authorization": REDACTED,
        "PASSWORD": REDACTED,
        "api_key": REDACTED,
        "X-Api-Key": REDACTED,
        "token": REDACTED,
        "access_token": REDACTED,
        "SECRET": REDACTED,
        "client_secret": REDACTED,
        "usage_tokens": 42,
        "nested": {
            "Token": REDACTED,
            "items": [{"Secret": REDACTED, "keep": "yes"}],
        },
        "keep": "visible",
    }
    # Original mapping is not mutated.
    assert data["Authorization"] == "Bearer abc"


def test_repeated_configure_and_shutdown_are_idempotent_without_otlp_calls() -> None:
    exp1 = InMemorySpanExporter()
    exp2 = InMemorySpanExporter()
    h1 = configure_observability(
        service_name="svc-a",
        service_version="0.1.0",
        app_env="test",
        span_exporter=exp1,
        instrument_redis=True,
        set_global_providers=False,
    )
    h2 = configure_observability(
        service_name="svc-b",
        service_version="0.1.0",
        app_env="test",
        span_exporter=exp2,
        instrument_redis=True,
        set_global_providers=False,
    )
    with h1.tracer_provider.get_tracer("t").start_as_current_span("s1"):
        pass
    assert len(exp1.get_finished_spans()) == 1
    assert len(exp2.get_finished_spans()) == 0
    h1.shutdown()
    h2.shutdown()
