---
id: CR-SCOPE-001
title: Scope Control
severity: blocker
applies_to: [all-agents]
---
# CR-SCOPE-001: Scope Control

## Statement
Change only what the current task requires. Report anything else you find. Do not fix it.

## Rationale
Unrequested changes make review harder, add risk and break the link between a change and the requirement it serves.

## MUST
- Keep diffs limited to the files and behaviour that the current `T-xxx` describes.
- Log anything out of scope (bugs, tech debt, improvements) as a note, a `bug-report.md` or a proposed task.
- Ask before touching locked areas: `project/architecture/**`, `project/BASELINE.md`, `core/**`.
- Get explicit human approval for destructive operations: deleting files outside the task, dropping data, force-pushing, mass renames.

## MUST NOT
- Refactor, reformat or "clean up" unrelated code.
- Upgrade dependencies, change build config or CI unless the task requires it.
- Implement "nice to have" items that are not in the spec.
- Edit files under `agentkit/core/**` inside a project repository.

## Examples
**Compliant**: Task T-004 adds a validation rule. The diff touches the validator, its test and a changelog line. The agent spots an unrelated NPE and notes it in the task report.
**Violating**: Task T-004. The agent also reformats 30 files, renames a package and bumps Spring Boot.

## How agents verify
- Run `git diff --stat` and check that every changed file is justified by the task.
- Check that no locked paths appear in the diff.

## Exceptions process
If the task cannot be done without an out-of-scope change, stop. Explain why and ask the human. If they agree, update `tasks.md` (add or modify a task) through `workflows/change-request.md`.
