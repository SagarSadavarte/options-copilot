# Workflow 01: Requirements

> Stage 1 of the SDD lifecycle. Define the problem, scope, user stories, acceptance criteria, NFRs, and security/tenancy constraints before any design begins.

## Persona to Adopt

- Start from `agentkit/core/personas/persona-base.md`.
- Adopt `agentkit/core/personas/persona-product-owner.md` (plus any project overlay in `agentkit/project/personas/`).
- Consult `agentkit/core/personas/persona-security-engineer.md` for threat and tenancy boundaries.

## Inputs

- User request, feature brief, or roadmap entry for `<module>`.
- `agentkit/project/BASELINE.md` and `agentkit/project/project.yaml`.
- Relevant locked architecture documents in `agentkit/project/architecture/`.
- Existing module specs in `agentkit/project/specifications/` (to check cross-module dependencies).
- Template: `agentkit/core/templates/requirements.md`.

## Steps

1. **Verify Context & Scope:** Read `BASELINE.md`, `project.yaml`, and relevant architecture docs. Confirm the module name/ID and that it does not duplicate existing capabilities.
2. **Scaffold the Spec:** Create `agentkit/project/specifications/<module>/requirements.md` from `templates/requirements.md` with `status: Draft`. (If the module folder is new, also create `INDEX.md` from `templates/module-spec-index.md`.)
3. **Define Problem, Goals & Non-Goals:** State the problem clearly in business terms. Explicitly list Non-Goals to prevent scope creep (`CR-SCOPE-001`).
4. **Identify Users & Personas:** List every human and system actor interacting with the module, including their roles and permissions.
5. **Write User Stories (`REQ-xxx`):** Assign stable sequential IDs (`REQ-001`, `REQ-002`, …). Keep each requirement atomic, testable, and free of premature implementation details.
6. **Write Acceptance Criteria (`AC-xxx`):** For every `REQ-xxx`, write concrete `Given / When / Then` scenarios (`AC-001`, `AC-002`, …) covering happy paths, validation failures, edge cases, and authorization/tenancy denials.
7. **Specify NFRs, Security & Tenancy:** Document latency, throughput, availability, auditability, data retention, tenant isolation (`CR-TENANT-001`), and AI boundaries (`CR-AI-001`, `CR-RAG-001`) if applicable.
8. **Capture Open Questions:** Record any ambiguities or decisions needed from humans. Do **not** guess answers to business or security questions.
9. **Self-Review & Submit:** Run `agentkit/core/checklists/spec-review.md` (Requirements section) and `agentkit/core/checklists/definition-of-ready.md`. Set `status: In Review` and present to the human for approval.

## Outputs

- `agentkit/project/specifications/<module>/requirements.md` (`status: In Review`).
- `agentkit/project/specifications/<module>/INDEX.md` (created or updated).
- Summary of open questions requiring human decisions.

## Gate Checklist (Exit to Stage 02: Design)

- [ ] Front-matter has `status: Approved`, `owner`, `version`, and human approval recorded.
- [ ] Problem statement, Goals, and Non-Goals are explicit and unambiguous.
- [ ] Every `REQ-xxx` maps to at least one testable `Given / When / Then` `AC-xxx`.
- [ ] NFRs, security, RBAC, and multi-tenancy expectations are stated.
- [ ] Zero unresolved blocking Open Questions remain.
- [ ] No production code has been written.
