# AGENTS.md — AgentKit Entry Point

> This is the **single source of truth** for every coding agent working in this repo
> (Antigravity, Claude Code, Devin, Cursor, Copilot, Windsurf, OpenHands, Codex, …).
> Tool-specific files (`CLAUDE.md`, `.agents/`, `.cursor/`, `.github/copilot-instructions.md`, `.windsurfrules`, `.devin/`) only point here.

## 1. Read Before Acting (in order)

1. `agentkit/project/BASELINE.md`: the current project state. It is **authoritative**.
2. `agentkit/INDEX.md`: map of everything in AgentKit.
3. `agentkit/project/project.yaml`: profile, stage (`mvp`/`production`), stack, layout, commands, active personas/standards, and any `rules.not_applicable` declarations.
4. `agentkit/core/rules/`: universal guardrails. **Never violate them.** (Conditional architecture rules explicitly listed under `rules.not_applicable` with a reason in `project.yaml` do not apply; non-negotiable universal rules always apply.)
5. `agentkit/project/rules/`: project invariants. **Never violate them.**
6. The **spec** for your current task in `agentkit/project/specifications/<module>/`.
7. The relevant `agentkit/core/standards/` and `agentkit/project/guides/`.
   - **Dashboard Shell Pack:** If `agentkit/project/config/ui-shell.json` exists and has `"enabled": true`, read `agentkit/core/standards/ui-dashboard-shell.md` and `agentkit/core/rules/ui-shell-required.md` before any UI work.
8. Adopt the persona for your role from `agentkit/core/personas/` or `agentkit/project/personas/`.
   Always start from `persona-base.md`.

## 2. Precedence (highest first)

1. Core rules (security, secrets, spec-driven gate, scope control)
2. Project rules and architecture (`agentkit/project/architecture/`, locked)
3. The approved spec for the current task
4. Core standards, then project overrides in `project.yaml`
5. Guides, then personas

If two sources conflict, **STOP and ask the human**. Do not guess. Do not silently pick one.

## 3. Spec-Driven Development (mandatory)

```
Requirements → Design → Tasks → Implement (TDD) → Verify → Close
```

- Workflow: `agentkit/core/workflows/sdd-lifecycle.md`
- Templates: `agentkit/core/templates/`
- **Hard gate:** do not write production code unless `requirements.md`, `design.md` and `tasks.md` for the module all have `status: Approved` in their front-matter.
- Only a human may set `status: Approved`. Agents may propose `status: In Review`.
- Implement **one task at a time** from `tasks.md`. Tick it off and reference the task ID in each commit.
- If implementation reveals that the spec is wrong, stop, update the spec, mark it `In Review`, and ask.

## 4. Non-Negotiable Guardrails (summary; full text in rules/)

- No hardcoded secrets, keys, tokens or credentials. Ever.
- No changes outside the scope of the current task or spec.
- No new dependencies without listing them in the design spec.
- Never invent APIs, libraries, files or facts. Verify them first.
- Tests first: red → green → refactor. No task is done without passing tests.
- Never edit `agentkit/project/architecture/**` or `agentkit/project/BASELINE.md` unless explicitly asked.
- Never edit `agentkit/core/**` inside a project repo. Core changes go to the central AgentKit repo and are pulled in with `agentkit/core/scripts/sync-core.ps1`.
- Destructive operations (dropping data, force-pushing, deleting files outside the task) require explicit human approval.

## 5. Commands

Build, test, lint and run commands are defined in `agentkit/project/project.yaml` under `commands:`. Use them. Do not improvise.

## 6. Definition of Done

See `agentkit/core/checklists/definition-of-done.md`. Report against it when you finish a task.
