# Workflow 03: Tasks

> Stage 3 of the SDD lifecycle. Decompose the approved design into a sequenced, verifiable, test-first implementation plan.

## Persona to Adopt

- Start from `agentkit/core/personas/persona-base.md`.
- Adopt the Tech Lead / Architect persona (`persona-ddd-architect.md` or project lead persona in `agentkit/project/personas/`).

## Inputs

- Approved `agentkit/project/specifications/<module>/requirements.md` (`status: Approved`).
- Approved `agentkit/project/specifications/<module>/design.md` (`status: Approved`).
- `agentkit/project/project.yaml` (commands, stack, test tooling).
- Template: `agentkit/core/templates/tasks.md`.

## Steps

1. **Verify Entry Gate:** Confirm both `requirements.md` and `design.md` have `status: Approved`. If either is not approved, stop.
2. **Scaffold Tasks Spec:** Create `agentkit/project/specifications/<module>/tasks.md` from `templates/tasks.md` with `status: Draft`.
3. **Decompose Vertically & Sequentially:** Break the design into small, independently testable tasks (`T-001`, `T-002`, …). Each task should be completable in one focused TDD session and one clean commit.
4. **Order by Dependency:** Sequence tasks so foundational pieces come first (e.g., migrations/domain model → repositories/outbox → application services/commands → API/events → UI/integration → security/isolation tests).
5. **Define Test-First & DoD per Task:** For every task, specify:
   - Exact `REQ-xxx` and `AC-xxx` IDs it satisfies.
   - The failing tests to write first (red step).
   - Files/components in scope.
   - Explicit per-task Definition of Done.
   - Dependencies on earlier task IDs.
6. **Check Coverage:** Verify every `REQ-xxx`, `AC-xxx`, and design component (including NFRs, observability, and negative security/tenancy tests) is covered by at least one task.
7. **Self-Review & Submit:** Run `checklists/spec-review.md` (Tasks section). Set `status: In Review` and present to the human for approval.

## Outputs

- `agentkit/project/specifications/<module>/tasks.md` (`status: In Review`).
- Updated `agentkit/project/specifications/<module>/INDEX.md`.

## Gate Checklist (Exit to Stage 04: Implement)

- [ ] `requirements.md`, `design.md`, and `tasks.md` **all** have `status: Approved` set by a human.
- [ ] Every `REQ-xxx` and `AC-xxx` is covered by at least one task `T-xxx`.
- [ ] Every task specifies a test-first plan, clear scope, and concrete DoD.
- [ ] Tasks are small, ordered by dependency, and include negative/security/tenancy tests.
- [ ] No out-of-spec tasks or unlisted dependencies exist.
