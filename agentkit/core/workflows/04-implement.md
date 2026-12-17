# Workflow 04: Implement

> Stage 4 of the SDD lifecycle. Execute approved tasks **one at a time** using strict TDD (Red → Green → Refactor) and disciplined commits.

## Persona to Adopt

- Start from `agentkit/core/personas/persona-base.md`.
- Adopt the role persona matching the current task (e.g., Backend Engineer, Frontend Engineer, Data Engineer, AI Engineer from `agentkit/core/personas/` or `agentkit/project/personas/`).

## Inputs

- Approved `requirements.md`, `design.md`, and `tasks.md` in `agentkit/project/specifications/<module>/`.
- `agentkit/project/project.yaml` (`commands:` for build, test, lint, format).
- Core and project rules (`agentkit/core/rules/`, `agentkit/project/rules/`) and applicable coding standards (`agentkit/core/standards/`).

## Steps

1. **Verify Hard Gate (`CR-SDD-001`):** Check the front-matter of `requirements.md`, `design.md`, and `tasks.md`. All three **must** show `status: Approved`. If any does not, STOP immediately.
2. **Select the Next Task:** Pick the first unchecked task `T-xxx` in `tasks.md` whose dependencies are complete. Confirm its scope, linked `REQ-xxx`/`AC-xxx`, and test-first plan.
3. **Red — Write Failing Tests First:**
   - Write unit, integration, contract, or security tests covering the task's `AC-xxx` and edge cases (`rule-tdd-discipline.md`, `rule-red-green-refactor.md`).
   - Run the test command from `project.yaml` and confirm the new tests **fail for the expected reason**.
4. **Green — Minimal Implementation:**
   - Write the minimal production code required to make the failing tests pass while respecting all core/project rules and standards.
   - Run the test suite and confirm all new and existing tests pass.
5. **Refactor — Clean Up Safely:**
   - Improve clarity, naming, modularity, and adherence to standards without adding unrequested behavior (`rule-scope-control.md`).
   - Re-run tests, build, and linters from `project.yaml`. Confirm everything is green.
6. **Handle Spec Gaps Immediately:** If you discover that `requirements.md`, `design.md`, or `tasks.md` is wrong, ambiguous, or missing something needed for the task, **STOP**. Do not improvise or silently edit the spec; follow [`change-request.md`](./change-request.md).
7. **Tick Off & Commit per Task:**
   - Check off `T-xxx` in `tasks.md`.
   - Verify the diff contains only changes within `T-xxx`'s scope and no secrets (`rule-secrets.md`).
   - Commit with a conventional message referencing the task ID (e.g., `feat(<module>): <summary> [T-001]`) following `rule-git-hygiene.md`.
8. **Repeat:** Move to the next task in `tasks.md` until all tasks are complete.

## Outputs

- Clean, atomic commits—one per completed task `T-xxx`—with passing tests and linters.
- Updated `tasks.md` with completed task checkboxes ticked.

## Gate Checklist (Exit to Stage 05: Verify)

- [ ] Every task `T-xxx` in `tasks.md` is checked off and linked to a commit.
- [ ] Every task followed Red → Green → Refactor with tests written before production code.
- [ ] Full build, test suite, and linter commands from `project.yaml` pass with zero errors.
- [ ] No changes exist outside the approved spec scope.
- [ ] No secrets, debug leftovers, or unapproved dependencies were introduced.
