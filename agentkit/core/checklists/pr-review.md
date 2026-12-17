# Pull Request Review Checklist

> Used by reviewers (human or agent) before approving any PR or completing Stage 05 (`05-verify.md`).

## 1. Spec & Traceability
- [ ] PR references the module spec and specific task ID(s) (`T-xxx`).
- [ ] All three module spec files (`requirements.md`, `design.md`, `tasks.md`) are `status: Approved`.
- [ ] Diff stays strictly within the stated task scope; no drive-by refactors or unrelated edits.

## 2. Correctness & Domain Integrity
- [ ] Business invariants live in the domain model, not scattered across controllers or UI (`rule-ddd-discipline.md`).
- [ ] Edge cases, null/empty inputs, boundary values, and failure paths are handled explicitly.
- [ ] Concurrency, idempotency, and transaction boundaries are sound.
- [ ] External event publishing uses the transactional outbox (`CR-OUTBOX-001`); consumers deduplicate by `eventId` (`CR-EDA-001`).

## 3. Tests & Verification
- [ ] New behavior is covered by clear, deterministic unit and/or integration tests.
- [ ] Negative tests cover invalid inputs, unauthorized access, and cross-tenant isolation.
- [ ] Tests assert observable behavior rather than brittle internal mocks.
- [ ] All CI / `project.yaml` commands pass without skipped or flaky tests.

## 4. Security & Privacy
- [ ] No secrets, credentials, or sensitive PII in code, fixtures, or logs (`rule-secrets.md`).
- [ ] Authorization and `tenantId` scoping come from verified server-side auth context (`CR-TENANT-001`).
- [ ] Any AI/RAG code preserves deterministic authority and tenant pre-filtering (`CR-AI-001`, `CR-RAG-001`).
- [ ] No unapproved dependencies were added (`rule-dependencies.md`).

## 5. Maintainability & Hygiene
- [ ] Code adheres to the active language/framework standards in `agentkit/core/standards/`.
- [ ] Names are clear, functions are cohesive, and error messages are actionable without leaking internals.
- [ ] Migrations are safe, indexed, and backward-compatible where required.
- [ ] Commits are clean, logical, and follow `rule-git-hygiene.md`.
