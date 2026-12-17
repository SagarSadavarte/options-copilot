---
status: Draft # Draft | In Review | Approved (Human only)
module: <module-id-and-name>
owner: <human-owner>
version: 0.1.0
requirements_version: 0.1.0
approved_by: ""
approved_at: ""
---
# Design: <Module Name>

## 1. Context

Brief technical summary of the module, its purpose, and links to `requirements.md` and upstream/downstream modules.

## 2. Architecture Fit

- **Bounded Context:** `<context-name>`
- **Service / Deployment Unit:** `<service-name>`
- **Upstream Dependencies:** `<services / events / APIs consumed>`
- **Downstream Consumers:** `<services / events / APIs served>`
- **Locked Architecture Alignment:** Confirm compliance with `agentkit/project/architecture/` and note any constraints.

## 3. Components

| Component / Package | Responsibility | Layer (Domain / App / Infra / UI) |
|---|---|---|
| `<ComponentA>` | ... | Domain |
| `<ComponentB>` | ... | Application |

*(Optional: include a Mermaid `flowchart LR` or `sequenceDiagram` showing interactions.)*

## 4. Domain Model & Aggregates

- **Aggregate Root(s):** `<AggregateName>` — identity, lifecycle states, and enforced invariants.
- **Entities & Value Objects:** `<Entity>`, `<ValueObject>` — validation rules and immutability.
- **Domain Services:** `<DomainService>` — pure deterministic logic spanning aggregates (if any).
- **State Transitions:** Allowed transitions and invalid-transition errors.

## 5. Commands

| Command | Actor / AuthZ | Target Aggregate | Preconditions / Invariants | Emitted Event(s) |
|---|---|---|---|---|
| `<CreateXCommand>` | `<Role>` | `<Aggregate>` | ... | `<XCreated>` |

## 6. Events

### Published Events (via Transactional Outbox — `CR-OUTBOX-001`)

| Event Type | Version | Trigger | Partition Key | Payload Summary |
|---|---|---|---|---|
| `<XCreated>` | `1` | `<CreateXCommand>` | `<aggregateId>` | `{ id, tenantId, ... }` |

### Consumed Events (Idempotent — `CR-EDA-001`)

| Event Type | Source Context | Idempotency Key | Handling / Side Effect |
|---|---|---|---|
| `<YCompleted>` | `<OtherContext>` | `eventId` | ... |

## 7. APIs / OpenAPI Sketch

Document endpoints, methods, auth scopes, request/response schemas, status codes, and idempotency keys (`CR-API-001`).

```yaml
# OpenAPI sketch
paths:
  /api/v1/<resources>:
    post:
      summary: Create resource
      security: [bearerAuth: []]
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [name]
              properties:
                name: { type: string }
      responses:
        "201": { description: Created }
        "400": { description: Validation error }
        "403": { description: Forbidden }
```

## 8. Data Model

- **Tables / Collections:** Schema definitions, primary keys, foreign keys, unique constraints, and indexes.
- **Multi-Tenancy (`CR-TENANT-001`):** `tenant_id` columns, composite indexes `(tenant_id, id)`, and RLS policies (if applicable).
- **Outbox & Deduplication Tables:** Outbox table usage and `processed_events` table.
- **Migrations:** Forward-compatible migration plan (expand/contract where zero-downtime is required).
- **Cache / Object Storage / Vector Keys:** Exact tenant-prefixed key formats.

## 9. Security

- **Authentication & Authorization:** Exact RBAC/ABAC checks at API and application boundaries.
- **Tenant Isolation:** How `tenantId` is derived from auth context and enforced in queries, caches, files, and events.
- **Input Validation & Sanitization:** Boundary validation rules and payload size limits.
- **Secrets & Cryptography:** Secret references (never hardcoded, `CR-SEC-001` / `rule-secrets.md`), encryption at rest/in transit.
- **AI / RAG Controls (if applicable):** Deterministic authority boundaries (`CR-AI-001`), mandatory pre-filtered vector retrieval (`CR-RAG-001`), prompt-injection defenses.

## 10. Observability

- **Structured Logs:** Key fields (`correlationId`, `causationId`, `tenantId`, `aggregateId`) — zero PII/secrets.
- **Metrics:** Counters, histograms, and gauges (latency, error rate, outbox lag, business events).
- **Tracing:** Span boundaries across HTTP, DB, outbox relay, and async consumers.
- **Alerts:** Thresholds and runbook pointers for critical failure states.

## 11. Failure Modes & Resilience

| Failure Mode | Detection | Mitigation / Recovery |
|---|---|---|
| Duplicate event delivery | `processed_events` check | Idempotent no-op |
| Downstream timeout | Client timeout / circuit breaker | Bounded retry with backoff + DLQ |
| Broker unavailable | Outbox lag alert | Outbox retains rows until relay recovers |

## 12. Testing Strategy

- **Unit Tests:** Domain aggregates, value objects, invariants, deterministic calculators.
- **Integration Tests:** Persistence, migrations, RLS/tenant scoping, transactional outbox atomicity.
- **Contract / API Tests:** OpenAPI schema compliance, error codes, event envelope validation.
- **Security & Negative Tests:** Cross-tenant access denial, RBAC bypass attempts, invalid input fuzzing, RAG isolation sentinel test (if applicable).

## 13. Dependencies Added

List every new library, package, or external service (`rule-dependencies.md`). Write `None` if no new dependencies are needed.

| Dependency | Version | Purpose | License | Risk / Justification |
|---|---|---|---|---|
| `None` | — | — | — | — |

## 14. Alternatives Considered

| Option | Pros | Cons | Why Rejected / Chosen |
|---|---|---|---|
| Option A (Chosen) | ... | ... | ... |
| Option B | ... | ... | ... |

## 15. ADR Links

- [ADR-XXXX: Title](../../adr/ADR-XXXX-title.md) *(or `None`)*

## 16. Traceability (`REQ → Design`)

| Requirement | Acceptance Criteria | Design Section(s) / Component(s) |
|---|---|---|
| `REQ-001` | `AC-001`, `AC-002` | Sections 4, 5, 7, 8 (`<Aggregate>`, `POST /api/v1/...`) |

## Change Log

| Version | Date | Author | Summary |
|---|---|---|---|
| 0.1.0 | YYYY-MM-DD | `<author>` | Initial draft |
