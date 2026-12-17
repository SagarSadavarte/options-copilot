---
id: standard-events
version: 1.0.0
applies_to: ["**/events/**", "**/messaging/**", "**/*.avsc", "**/asyncapi*.yaml"]
---
# Domain & Integration Events Standard

## Rules
1. MUST wrap every integration event in this envelope:

   | Field | Type | Rule |
   |---|---|---|
   | `eventId` | UUIDv7 | unique, used for dedup |
   | `eventType` | string | `<domain>.<aggregate>.<PastTenseVerb>`, e.g. `billing.invoice.InvoiceApproved` |
   | `version` | int | payload schema major version |
   | `tenantId` | UUID | required for tenant-owned data |
   | `correlationId` | string | carried from the originating request |
   | `causationId` | UUID | `eventId` or command ID that caused this event |
   | `occurredAt` | ISO-8601 UTC | when the business fact happened |
   | `producer` | string | emitting service name |
   | `payload` | object | event-specific data |

2. MUST name events as past-tense business facts (`PaymentReceived`, not `ReceivePayment` or `PaymentEvent`). Commands are imperative and are a separate concept.
3. MUST keep events immutable. A published event MUST NOT be changed; publish a correcting event instead.
4. Payloads MUST include the aggregate ID and enough data for consumers to act. SHOULD avoid embedding entire aggregates. MUST NOT include secrets, and SHOULD minimise PII (reference by ID).
5. Versioning: additive, optional fields → same version. Breaking change → bump `version`, publish both versions during migration, and document it in AsyncAPI.
6. Consumers MUST ignore unknown fields (tolerant reader).
7. MUST emit integration events through the transactional outbox, in the same transaction as the state change.
8. MUST separate internal domain events (in-process) from public integration events (contract). Only integration events cross service boundaries.
9. MUST document every integration event in AsyncAPI, with an owner and an example.

## Examples
```json
// GOOD
{
  "eventId": "0190a1b2-7c3d-7e4f-8a9b-0c1d2e3f4a5b",
  "eventType": "billing.invoice.InvoiceApproved",
  "version": 1,
  "tenantId": "0190a000-0000-7000-8000-000000000001",
  "correlationId": "req-7f3a",
  "causationId": "0190a1b1-....",
  "occurredAt": "2026-01-10T12:00:00Z",
  "producer": "billing-service",
  "payload": { "invoiceId": "0190...", "amount": "120.00", "currency": "EUR" }
}
// BAD
{ "type": "updateInvoice", "data": { ...entire entity incl. customer email... } }
```

## Tooling
- JSON Schema/Avro in the schema registry. AsyncAPI lint in CI.
- Shared envelope library with a contract test asserting the required fields.
