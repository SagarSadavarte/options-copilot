# AgentKit Canonical Slash Commands

This directory (`agentkit/core/commands/`) holds the **canonical, tool-agnostic SDD slash commands** shipped as part of AgentKit Core.

## How Deployment Works

Do not edit tool-specific command copies directly in downstream project repositories. Instead, maintain commands here in `agentkit/core/commands/` and deploy or sync them with the Core scripts:

- **`agentkit/core/scripts/install.ps1` / `install.sh`** — Copies these canonical commands into a target repository's tool adapters:
  - `.agents/workflows/` (Antigravity / universal workflow adapter)
  - `.claude/commands/` (Claude Code slash commands)
- **`agentkit/core/scripts/sync-core.ps1` / `sync-core.sh`** — Pulls updated `agentkit/core/` (including `core/commands/`) from the central AgentKit repository and refreshes `.agents/workflows/` and `.claude/commands/` without touching `agentkit/project/`.

## Canonical SDD Commands

| Command | File | SDD Stage | Workflow |
|---|---|---|---|
| `/project-init` | [`project-init.md`](./project-init.md) | 00 — Project Bootstrap | Interactive project.yaml, BASELINE.md, product/ & architecture/ setup |
| `/spec-new` | [`spec-new.md`](./spec-new.md) | 01 — Requirements | `agentkit/core/workflows/01-requirements.md` |
| `/spec-design` | [`spec-design.md`](./spec-design.md) | 02 — Design | `agentkit/core/workflows/02-design.md` |
| `/spec-tasks` | [`spec-tasks.md`](./spec-tasks.md) | 03 — Tasks | `agentkit/core/workflows/03-tasks.md` |
| `/spec-implement` | [`spec-implement.md`](./spec-implement.md) | 04 — Implement (TDD) | `agentkit/core/workflows/04-implement.md` |
| `/spec-verify` | [`spec-verify.md`](./spec-verify.md) | 05 — Verify | `agentkit/core/workflows/05-verify.md` |
| `/spec-close` | [`spec-close.md`](./spec-close.md) | 06 — Close | `agentkit/core/workflows/06-close.md` |
