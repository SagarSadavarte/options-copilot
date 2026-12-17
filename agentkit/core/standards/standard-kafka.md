---
id: standard-kafka
version: 1.0.0
applies_to: ["**/messaging/**", "**/*.avsc", "**/*.proto", "**/topics/**"]
---
# Kafka Standard

## Rules
### Topics
1. MUST name topics `<domain>.<aggregate>.<event-kind>.v<major>` in lowercase with dots, e.g. `billing.invoice.events.v1`. Use the suffixes `.retry` and `.dlq` for retry and dead-letter topics.
2. MUST create topics through IaC (Terraform/Strimzi/JulieOps). MUST disable auto-create in every environment above local.
3. MUST set an explicit partition count, `replication.factor ≥ 3`, `min.insync.replicas = 2`, and retention per topic.

### Keys & Ordering
4. MUST key messages by `<tenantId>:<aggregateId>` so that all events for one aggregate keep their order.
5. MUST NOT rely on ordering across partitions or keys. Consumers needing order MUST work per key.

### Schemas
6. MUST register schemas (Avro/Protobuf/JSON Schema) in a schema registry with `BACKWARD` (or `FULL`) compatibility.
7. Breaking changes MUST go to a new topic major version (`.v2`), with a dual-publish migration window.
8. MUST use the event envelope from `standard-events.md`.

### Producers
9. MUST set `enable.idempotence=true` and `acks=all`. MUST publish through the transactional outbox, never directly inside a DB transaction.

### Consumers
10. MUST be idempotent: deduplicate on `eventId` (processed-events table or upsert semantics).
11. MUST commit offsets only after processing succeeds. Auto-commit MUST be disabled.
12. MUST retry transient errors with bounded exponential backoff (non-blocking retry topics). Send poison or non-retryable messages to the DLQ with error headers (`x-exception`, `x-original-topic`, `x-retry-count`).
13. MUST monitor and alert on DLQ depth and consumer lag. DLQ replay MUST be a documented runbook.
14. MUST set the tenant context from the envelope before processing, and clear it afterwards.
15. SHOULD name consumer groups `<service>.<purpose>`.

## Examples
```java
// GOOD
kafka.send("billing.invoice.events.v1", tenantId + ":" + invoiceId, envelope);

@KafkaListener(topics = "billing.invoice.events.v1", groupId = "notification.invoice-mailer")
void on(EventEnvelope<InvoiceApproved> e) {
  if (processed.exists(e.eventId())) return;   // idempotent
  TenantContext.run(e.tenantId(), () -> mailer.send(e.payload()));
  processed.mark(e.eventId());
}

// BAD
kafka.send("invoices", null, json);  // no key, unversioned topic, no schema
```

## Tooling
- Spring Kafka `DefaultErrorHandler` + `@RetryableTopic`, Schema Registry compatibility check in CI.
- Testcontainers Kafka for integration tests. Lag monitoring with Burrow/Prometheus exporter.
