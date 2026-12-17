# Workflow 02: Design

> Stage 2 of the SDD lifecycle. Translate approved requirements into a concrete, architecture-compliant technical design.

## Persona to Adopt

- Start from `agentkit/core/personas/persona-base.md`.
- Adopt `agentkit/core/personas/persona-ddd-architect.md` (plus any project overlay in `agentkit/project/personas/`).
- Consult `agentkit/core/personas/persona-security-engineer.md` for threat modeling, authZ, and tenant/RAG isolation.

## Inputs

- Approved `agentkit/project/specifications/<module>/requirements.md` (`status: Approved`).
- `agentkit/project/BASELINE.md`, `agentkit/project/project.yaml`, and locked `agentkit/project/architecture/` docs.
- Relevant `agentkit/core/rules/` and `agentkit/core/standards/`.
- Template: `agentkit/core/templates/design.md` (and `templates/adr.md` for significant architectural choices).

## Steps

1. **Verify Entry Gate:** Confirm `requirements.md` has `status: Approved`. If not, stop and complete Stage 01 first.
2. **Scaffold Design Spec:** Create `agentkit/project/specifications/<module>/design.md` from `templates/design.md` with `status: Draft`.
3. **Map Architecture Fit:** Document how the module fits into existing bounded contexts, services, and dependency boundaries without contradicting locked architecture docs.
4. **Model Domain & Contracts:**
   - Define aggregates, entities, value objects, and domain invariants (`rule-ddd-discipline.md`).
   - Define commands and published/consumed domain events with standard envelopes and outbox usage (`rule-event-driven-design.md`, `rule-outbox-pattern.md`).
   - Sketch REST/GraphQL/Async APIs (OpenAPI/AsyncAPI contracts) following `rule-api-first.md`.
5. **Design Data Model & Storage:** Specify tables, indexes, constraints, migrations, tenant scoping/RLS (`rule-multi-tenancy.md`), and caching/storage keys.
6. **Design Security, AI & Observability:**
   - Detail authentication, RBAC, tenant isolation, input validation, and secrets handling (`rule-security.md`, `rule-secrets.md`).
   - If AI/RAG is involved, document deterministic boundaries and vector/prompt isolation (`rule-ai-boundaries.md`, `rule-rag-isolation.md`).
   - Specify structured logs, metrics, traces, and alerts.
7. **Analyze Failure Modes & Testing Strategy:** Document retries, timeouts, idempotency, DLQs, circuit breakers, graceful degradation, and the test pyramid (unit, integration, contract, security/isolation).
8. **Declare Dependencies & Alternatives:** List every new library/package (`rule-dependencies.md`) with justification, and document considered alternatives. Create ADRs (`templates/adr.md`) for non-trivial decisions.
9. **Verify Traceability:** Fill the `REQ-xxx → Design` traceability table so every requirement is covered and nothing extra is invented.
10. **Self-Review & Submit:** Run `checklists/spec-review.md` (Design section) and `checklists/security-review.md` (design-level items). Set `status: In Review` and present to the human for approval.

## Outputs

- `agentkit/project/specifications/<module>/design.md` (`status: In Review`).
- Any new ADRs in `agentkit/project/adr/` (`status: Proposed`).
- Updated `agentkit/project/specifications/<module>/INDEX.md`.

## Gate Checklist (Exit to Stage 03: Tasks)

- [ ] `design.md` front-matter has `status: Approved` set by a human.
- [ ] Every `REQ-xxx` in `requirements.md` is mapped in the Design Traceability table.
- [ ] No conflicts with locked `project/architecture/` or core/project rules.
- [ ] All APIs, events, schemas, and new dependencies are explicitly documented.
- [ ] Security, tenancy, failure modes, and testing strategy are complete.
- [ ] Any required ADRs are drafted and linked.
