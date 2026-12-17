---
id: CR-SDD-001
title: Spec-Driven Development Gate
severity: blocker
applies_to: [all-agents, all-modules, production-code]
---
# CR-SDD-001: Spec-Driven Development Gate

## Statement
Agents must not write production code for a module until its `requirements.md`, `design.md` and `tasks.md` all have `status: Approved`. Only a human may set that status.

## Rationale
Specs are the contract between humans and agents. If you code without an approved spec, you get scope drift, rework and output nobody can audit. An approved spec also gives every change a clear line back to the requirement it serves.

## MUST
- Read all three spec files for the module before writing any code.
- Check that each file's front-matter shows `status: Approved`.
- Work only on tasks listed in `tasks.md`, **one at a time**.
- Link every change to a task ID (`T-xxx`), and each task to `REQ-xxx` / `AC-xxx`.
- If the spec turns out to be wrong or incomplete, stop and raise a change request (`workflows/change-request.md`).
- Set a spec to `status: In Review` when you propose it or change it.

## MUST NOT
- Set `status: Approved` yourself, or change an approval date or approver.
- Write production code while any of the three spec files is in `Draft` or `In Review`.
- Add features, endpoints or behaviour that the spec does not describe.
- Quietly change an approved spec to match code you have already written.

## Examples
**Compliant**
```text
specs/m04-portfolio/tasks.md  status: Approved
commit: feat(portfolio): add snapshot aggregate [T-003]
```
**Violating**
```text
design.md status: In Review → agent starts implementing controllers anyway
agent edits requirements.md front-matter to status: Approved
```

## How agents verify
1. Parse the front-matter of the three spec files. All must show `status: Approved`.
2. Confirm the current task exists in `tasks.md` and is not yet ticked.
3. Before each commit, check that the diff stays inside the task's stated scope.

## Exceptions process
Spikes or prototypes need explicit human permission, recorded in the task or in a `spikes/` note. Spike code must not be merged to main. Emergency hotfixes follow `workflows/change-request.md` (expedited path), and the spec must be updated within one working day.
