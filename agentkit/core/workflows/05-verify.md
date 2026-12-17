# Workflow 05: Verify

> Stage 5 of the SDD lifecycle. Independently verify that the implementation satisfies every requirement, acceptance criterion, NFR, and security guardrail.

## Persona to Adopt

- Start from `agentkit/core/personas/persona-base.md`.
- Adopt QA / Code Reviewer / `persona-security-engineer.md` (ideally distinct from the implementation pass, adopting a skeptical verification mindset).

## Inputs

- `requirements.md`, `design.md`, and completed `tasks.md` for `<module>`.
- Implementation diff / PR / commits for `<module>`.
- `agentkit/project/project.yaml` (`commands:`).
- Checklists: `definition-of-done.md`, `pr-review.md`, `security-review.md`.
- Template: `agentkit/core/templates/verification-report.md` (and `templates/bug-report.md` if defects are found).

## Steps

1. **Run Full Automated Suite:** Execute all build, unit, integration, contract, lint, and security/static-analysis commands defined in `project.yaml`. Record exact commands and results.
2. **Verify Acceptance Criteria (`AC-xxx`):** Walk through every `AC-xxx` in `requirements.md` and confirm concrete test or execution evidence proving it passes.
3. **Verify Design & Rule Compliance:** Check the implementation against `design.md` and all applicable core/project rules:
   - Domain invariants & boundaries (`rule-ddd-discipline.md`)
   - API contracts & versioning (`rule-api-first.md`)
   - Events & transactional outbox (`rule-event-driven-design.md`, `rule-outbox-pattern.md`)
   - Multi-tenancy & RAG/AI boundaries (`rule-multi-tenancy.md`, `rule-ai-boundaries.md`, `rule-rag-isolation.md`)
   - Secrets & dependencies (`rule-secrets.md`, `rule-dependencies.md`)
4. **Run Review Checklists:** Complete `checklists/pr-review.md`, `checklists/security-review.md`, and `checklists/definition-of-done.md`.
5. **Log Defects (If Any):** For any failure or discrepancy, file a bug report using `templates/bug-report.md` and return to Stage 04 (`04-implement.md`) to fix via TDD. Do **not** waive failures silently.
6. **Produce Verification Report:** Create `agentkit/project/specifications/<module>/verification-report.md` from `templates/verification-report.md` summarizing test evidence, traceability (`REQ → AC → Test`), checklist outcomes, and residual risks.
7. **Submit for Human Sign-Off:** Mark the verification report `status: In Review` and present findings to the human.

## Outputs

- `agentkit/project/specifications/<module>/verification-report.md` (`status: In Review`).
- Any defect reports (`templates/bug-report.md`) if verification failed.

## Gate Checklist (Exit to Stage 06: Close)

- [ ] All automated build, test, lint, and security checks pass cleanly.
- [ ] 100% of `REQ-xxx` and `AC-xxx` have verified passing evidence in `verification-report.md`.
- [ ] `checklists/pr-review.md`, `checklists/security-review.md`, and `checklists/definition-of-done.md` have zero open blockers.
- [ ] All defects found during verification are resolved and re-verified.
- [ ] Human has approved the verification report (`status: Verified`).
