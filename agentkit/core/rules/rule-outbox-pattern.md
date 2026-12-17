---
id: CR-OUTBOX-001
title: Transactional Outbox Pattern
severity: blocker
applies_to: [all-agents, messaging, persistence, domain-code]
---
# CR-OUTBOX-001: Transactional Outbox Pattern

## Statement
Every state change that publishes an external event must write the domain state and the outbox record in the same local database transaction. Direct broker publishing inside a domain transaction is forbidden.

## Rationale
Writing to a database and publishing to a message broker are two separate systems. Without a transactional outbox, a crash or network failure between the commit and the publish creates ghost events (published without committed state) or lost events (committed state never published). The outbox guarantees at-least-once delivery tied atomically to the state commit.

## MUST
- Persist the aggregate state change and the serialized outbox event record in the same local database transaction.
- Include in each outbox row: `id` (`eventId`), `aggregateType`, `aggregateId`, `eventType`, `eventVersion`, `tenantId` (in multi-tenant systems), `payload`, `headers` (including `correlationId` and `causationId`), `occurredAt`, and delivery tracking fields (`status` or `publishedAt`, `attempts`).
- Relay unpublished outbox rows to the broker via a separate, idempotent relay process (polling publisher with `SKIP LOCKED` or Change Data Capture).
- Partition or key broker messages by `aggregateId` (or tenant-scoped aggregate key) so events for the same aggregate preserve order.
- Pair the outbox with idempotent consumers (dedupe on `eventId`) because delivery is at-least-once (see `CR-EDA-001`).
- Monitor outbox lag, retry counts and dead-lettered/failed rows, and retain or archive published rows according to the project's retention policy.

## MUST NOT
- Publish directly to Kafka, RabbitMQ, SQS or any external broker inside a database transaction or right after `commit()` without an outbox.
- Use distributed two-phase commit (XA) between the database and the message broker.
- Delete an outbox row before the broker acknowledges the publish (unless using log-based CDC where the WAL captures the insert).
- Swallow relay publish errors silently or retry infinitely without backoff and alerting.

## Examples
**Compliant**
```java
@Transactional
public void approveOrder(OrderId id) {
    Order order = orderRepo.getOrThrow(id);
    OrderApproved event = order.approve();
    orderRepo.save(order);
    outboxRepo.save(OutboxRecord.from(event)); // same DB transaction
}
```
**Violating**
```java
@Transactional
public void approveOrder(OrderId id) {
    Order order = orderRepo.getOrThrow(id);
    OrderApproved event = order.approve();
    orderRepo.save(order);
    kafkaTemplate.send("orders.approved", event); // dual-write bug
}
```

## How agents verify
- Search command handlers and application services for direct broker client calls (`kafkaTemplate`, `rabbitTemplate`, `snsClient`, etc.) inside `@Transactional` or service methods.
- Verify that an integration test asserts both the domain row and the outbox row are persisted atomically, and that rolling back the transaction rolls back the outbox row.
- Verify the relay handles broker failures without losing or duplicating state transitions.

## Exceptions process
Purely ephemeral operational telemetry (metrics, traces, fire-and-forget UI notifications where loss is explicitly acceptable) may bypass the outbox only if documented in the module's `design.md` and approved by a human.
