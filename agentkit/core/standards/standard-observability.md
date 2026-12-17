---
id: standard-observability
version: 1.0.0
applies_to: ["**/*"]
---
# Observability Standard (Logs, Traces, Metrics & Health)

Every service MUST be observable by default through structured logs, distributed traces, RED/USE metrics, and standardized health endpoints.

## Rules
1. **Structured JSON logs**: MUST emit single-line JSON logs to `stdout`/`stderr` containing `timestamp` (ISO-8601 UTC), `level`, `service`, `env`, `version`, `message`, `tenantId`, `correlationId`, `causationId`, `traceId`, and `spanId`.
2. **No PII or secrets in logs**: MUST NEVER log passwords, tokens, API keys, session IDs, payment details, or raw PII (emails, names, phone numbers, national IDs). Mask or omit sensitive fields at the serializer/logger boundary.
3. **Log levels & discipline**: MUST use `ERROR` (actionable failure), `WARN` (recoverable anomaly), `INFO` (key lifecycle/business events), and `DEBUG` (disabled in production by default). MUST NOT log the same exception multiple times across call layers.
4. **Distributed tracing (OpenTelemetry)**: MUST instrument HTTP servers/clients, database queries, caches, and async messaging with OpenTelemetry. MUST propagate W3C `traceparent`/`tracestate` and `correlationId`/`causationId` across all sync and async hops.
5. **Trace attributes & sampling**: MUST attach `tenant.id` and `service.version` to spans. SHOULD use tail-based sampling in production (retain 100% of error and slow traces; sample healthy baseline traffic).
6. **RED metrics (services)**: MUST expose **Rate** (requests/sec), **Errors** (error count/rate by status/type), and **Duration** (latency histograms for p50/p95/p99) for every inbound endpoint and outbound dependency.
7. **USE metrics (resources)**: MUST expose **Utilization**, **Saturation**, and **Errors** for CPU, memory/GC, thread pools, DB connection pools, message consumer lag, and disk/network.
8. **Metric cardinality**: MUST NOT use unbounded high-cardinality values (`userId`, `requestId`, `entityId`, raw URLs with path params) as metric labels/tags. Use route templates (e.g., `/v1/invoices/{id}`) and bounded enums.
9. **Health checks**: MUST expose `/health/live` (process alive; no external dependency checks) and `/health/ready` (verifies critical dependencies like DB/broker with short timeouts). Health endpoints MUST be unauthenticated and MUST NOT leak internal versions or stack traces.
10. **SLO-based alerting**: SHOULD alert on user-facing SLO burn rates (error budget, p99 latency, consumer lag) rather than noisy raw resource thresholds, and attach a runbook link to every alert.

## Examples
```json
// GOOD: structured JSON log with correlation context and no PII/secrets
{"timestamp":"2026-04-12T10:15:30.123Z","level":"INFO","service":"billing-api","env":"prod",
 "version":"1.4.2","tenantId":"t_0190a1","correlationId":"corr_9f8a","causationId":"evt_7c21",
 "traceId":"4bf92f3577b34da6a3ce929d0e0e4736","spanId":"00f067aa0ba902b7",
 "message":"invoice.created","invoiceId":"inv_0190b2"}
```

```java
// BAD: unstructured log with PII/secret + unbounded metric label
System.out.println("User " + user.email() + " logged in with token " + jwt);
meterRegistry.counter("http.requests", "userId", user.id()).increment(); // cardinality explosion
```

## Tooling
- Tracing & Metrics: OpenTelemetry SDK + Collector, Micrometer / Prometheus, Grafana dashboards & Alertmanager.
- Logging: Logback Logstash JSON encoder (Java) / Pino (Node) / structlog (Python) with MDC/context propagation.
- Verification: CI lint/tests checking JSON log schema, absence of PII/secret patterns, and `/health/live` + `/health/ready` contracts.
