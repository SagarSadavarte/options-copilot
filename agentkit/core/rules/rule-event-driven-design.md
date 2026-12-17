---
id: CR-EDA-001
title: Event-Driven Design
severity: major
applies_to: [all-agents, messaging, domain-code]
---
# CR-EDA-001: Event-Driven Design

## Statement
State changes that matter outside an aggregate are published as immutable, versioned events with a standard envelope. Consumers are idempotent and tolerate duplicates and out-of-order delivery.

## Rationale
Events decouple bounded contexts, provide an audit trail and allow asynchronous scale. They work only if contracts and delivery semantics are disciplined.

## MUST
- Name events in the past tense after business facts: `OrderPlaced`, `PlanApproved`.
- Use the project's standard envelope. At minimum: `eventId`, `eventType`, `eventVersion`, `occurredAt`, `correlationId`, `causationId`, `payload`, plus the tenant identifier in multi-tenant systems.
- Treat published events as immutable public contracts. Version them (`eventVersion`) and evolve them in backward-compatible ways.
- Publish through the transactional outbox (see CR-OUTBOX-001).
- Make consumers idempotent: dedupe on `eventId` and keep a processed-message record.
- Propagate `correlationId`, and set `causationId` to the ID of the triggering command or event.
- Configure retries with backoff and route poison messages to a dead-letter queue (DLQ).
- Document events in the design spec, with an AsyncAPI sketch where possible.

## MUST NOT
- Publish events that expose internal persistence structure or sensitive data the consumer does not need.
- Make breaking changes to an existing event version. Publish a new version instead.
- Use events as remote procedure calls that expect a synchronous reply.
- Assume exactly-once delivery or global ordering.

## Examples
**Compliant**
```json
{ "eventId":"uuid","eventType":"PlanApproved","eventVersion":1,"occurredAt":"2026-01-01T00:00:00Z",
  "tenantId":"t-1","correlationId":"c-1","causationId":"cmd-9","payload":{"planId":"p-1"} }
```
**Violating**
```json
{ "type":"updatePlan", "data": { ...entire DB row... } }
```

## How agents verify
- Check new event classes against the envelope schema.
- Make sure a test covers duplicate delivery producing no double side-effects.
- Check the contract (schema) diff for breaking changes.

## Exceptions process
In-process domain events that never leave the bounded context can omit the outbox and the full envelope, as long as the design spec says so.
