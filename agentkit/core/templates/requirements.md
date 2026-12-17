---
status: Draft # Draft | In Review | Approved (Human only)
module: <module-id-and-name>
owner: <human-owner>
version: 0.1.0
approved_by: ""
approved_at: ""
---
# Requirements: <Module Name>

## 1. Problem

Describe the business or user problem this module solves, why it matters now, and what happens if we do not solve it.

## 2. Goals

- Goal 1: Measurable outcome.
- Goal 2: Measurable outcome.

## 3. Non-Goals

Explicitly list what is **out of scope** for this module to prevent scope creep.

- Non-Goal 1: ...
- Non-Goal 2: ...

## 4. Users & Personas

| Actor / Role | Description | Key Permissions / Constraints |
|---|---|---|
| `<Role A>` | ... | ... |
| `<System Actor>` | ... | ... |

## 5. User Stories (`REQ-xxx`)

| ID | Story (As a…, I want…, So that…) | Priority | Notes |
|---|---|---|---|
| `REQ-001` | As a `<role>`, I want to `<action>`, so that `<outcome>`. | Must | ... |
| `REQ-002` | As a `<role>`, I want to `<action>`, so that `<outcome>`. | Should | ... |

## 6. Acceptance Criteria (`AC-xxx`)

Write concrete, testable `Given / When / Then` scenarios covering happy paths, validation errors, edge cases, and authorization/tenancy denials.

### `AC-001` (links to `REQ-001`)
- **Given** `<initial state / precondition>`
- **When** `<action / event>`
- **Then** `<observable outcome>`

### `AC-002` (links to `REQ-001` — negative / error path)
- **Given** `<invalid input or unauthorized actor>`
- **When** `<action>`
- **Then** `<expected rejection / error behavior>`

## 7. Non-Functional Requirements (NFRs)

| Category | Requirement | Target / Metric |
|---|---|---|
| Performance / Latency | ... | e.g., p95 < 200ms |
| Throughput / Scale | ... | e.g., 100 req/s |
| Availability / Resilience | ... | e.g., 99.9% |
| Data Retention / Audit | ... | e.g., immutable audit log, 7-year retention |
| Accessibility / UX | ... | e.g., WCAG 2.1 AA (if UI) |

## 8. Security & Tenancy

- **Authentication & Authorization:** Required roles/scopes per operation; fail-closed behavior.
- **Multi-Tenancy (`CR-TENANT-001`):** Tenant ownership of all resources; cross-tenant isolation expectations.
- **Data Classification & Privacy:** PII/sensitive fields, encryption, masking, and deletion requirements.
- **AI & RAG Boundaries (if applicable, `CR-AI-001`, `CR-RAG-001`):** What remains strictly deterministic vs. AI-assisted; tenant/ACL isolation in retrieval.

## 9. Open Questions

| ID | Question | Owner | Status | Resolution |
|---|---|---|---|---|
| `Q-001` | ... | `<human>` | Open / Resolved | ... |

## 10. Traceability

| Requirement | Acceptance Criteria | Priority |
|---|---|---|
| `REQ-001` | `AC-001`, `AC-002` | Must |
| `REQ-002` | `AC-003` | Should |

## Change Log

| Version | Date | Author | Summary |
|---|---|---|---|
| 0.1.0 | YYYY-MM-DD | `<author>` | Initial draft |
