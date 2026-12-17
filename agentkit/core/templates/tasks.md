---
status: Draft # Draft | In Review | Approved (Human only)
module: <module-id-and-name>
owner: <human-owner>
version: 0.1.0
design_version: 0.1.0
approved_by: ""
approved_at: ""
---
# Tasks: <Module Name>

> Execute **one task at a time** following `agentkit/core/workflows/04-implement.md` (Red → Green → Refactor, one commit per task). Do not start until `requirements.md`, `design.md`, and `tasks.md` all have `status: Approved`.

## Task Summary Table

| ID | Status | Title | Links (`REQ` / `AC`) | Depends On | Commit |
|---|---|---|---|---|---|
| `T-001` | [ ] | `<Domain model & invariants>` | `REQ-001`, `AC-001` | — | |
| `T-002` | [ ] | `<Persistence, migration & tenant scoping>` | `REQ-001`, `AC-001` | `T-001` | |
| `T-003` | [ ] | `<Command handler & outbox event>` | `REQ-001`, `AC-001` | `T-002` | |
| `T-004` | [ ] | `<API endpoint & validation>` | `REQ-001`, `AC-001`, `AC-002` | `T-003` | |
| `T-005` | [ ] | `<Cross-tenant & RBAC negative tests>` | `REQ-001`, `AC-002` | `T-004` | |

---

## Detailed Task Specifications

### `T-001`: `<Task Title>`
- **Status:** `[ ]`
- **Links:** `REQ-001`, `AC-001`
- **Depends On:** None
- **Scope (Files / Components):** `<paths or packages to create/modify>`
- **Test-First Plan (Red):**
  - Write unit test(s) asserting `<expected domain behavior and invariant failures>`.
  - Run `<test command from project.yaml>` and verify failure before implementing.
- **Implementation Notes (Green / Refactor):**
  - Implement `<minimal domain code>` adhering to `design.md` Section 4.
- **Definition of Done:**
  - [ ] Failing tests written first and verified red.
  - [ ] Minimal implementation passes all new and existing tests.
  - [ ] Code formatted and linted with zero warnings/errors.
  - [ ] Committed with task ID `[T-001]`.

### `T-002`: `<Task Title>`
- **Status:** `[ ]`
- **Links:** `REQ-001`, `AC-001`
- **Depends On:** `T-001`
- **Scope (Files / Components):** `<migration, repository, entity mapping>`
- **Test-First Plan (Red):**
  - Write integration test asserting persistence, tenant scoping, and rollback behavior.
- **Implementation Notes (Green / Refactor):**
  - Implement schema migration and repository per `design.md` Section 8.
- **Definition of Done:**
  - [ ] Integration tests written first, then green.
  - [ ] Tenant isolation verified at DB layer.
  - [ ] Committed with task ID `[T-002]`.

---

## Coverage Check

Verify every `REQ-xxx` and `AC-xxx` from `requirements.md` appears in at least one task above.

| Requirement | Acceptance Criteria | Covered By Task(s) |
|---|---|---|
| `REQ-001` | `AC-001`, `AC-002` | `T-001`, `T-002`, `T-003`, `T-004`, `T-005` |

## Change Log

| Version | Date | Author | Summary |
|---|---|---|---|
| 0.1.0 | YYYY-MM-DD | `<author>` | Initial draft |
