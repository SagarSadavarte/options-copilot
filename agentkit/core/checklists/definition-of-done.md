# Definition of Done (DoD)

> Report against this checklist whenever completing a task (`04-implement.md`) or closing a module (`05-verify.md`, `06-close.md`).

## Spec & Scope Fidelity

- [ ] Implementation strictly matches approved `requirements.md`, `design.md`, and `tasks.md`.
- [ ] No out-of-scope changes, extra endpoints, or unapproved features were introduced (`rule-scope-control.md`).
- [ ] Any spec discoveries during implementation went through `workflows/change-request.md` and were re-approved by a human.
- [ ] All tasks in `tasks.md` are checked off and linked to commits (`[T-xxx]`).

## Quality & Testing (TDD)

- [ ] Every task followed Red → Green → Refactor (`rule-tdd-discipline.md`, `rule-red-green-refactor.md`).
- [ ] All automated build, unit, integration, and contract tests defined in `project.yaml` pass with zero failures.
- [ ] Every `AC-xxx` in `requirements.md` has passing automated test evidence.
- [ ] Linting, formatting, and static analysis checks pass with zero errors.

## Architecture, Security & Reliability

- [ ] No hardcoded secrets, tokens, keys, or credentials anywhere in code, tests, or logs (`rule-secrets.md`).
- [ ] Authentication, RBAC, input validation, and multi-tenant isolation (`CR-TENANT-001`) are enforced and covered by negative tests.
- [ ] External events use the standard envelope, idempotent consumers (`CR-EDA-001`), and the transactional outbox (`CR-OUTBOX-001`).
- [ ] AI/RAG components (if any) obey deterministic authority (`CR-AI-001`) and mandatory tenant pre-filtering (`CR-RAG-001`).
- [ ] Only dependencies listed in `design.md` were added (`rule-dependencies.md`).
- [ ] Structured logs, metrics, and error handling avoid leaking sensitive data.

## Documentation & Closure

- [ ] API contracts, event schemas, ADRs, and operational docs are updated to match the code.
- [ ] `verification-report.md` is complete and signed off by a human (`status: Verified`) for module completion.
- [ ] Git history is clean, atomic, and free of scratch files (`rule-git-hygiene.md`).
