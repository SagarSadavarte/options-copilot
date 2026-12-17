# AgentKit INDEX

AgentKit = **core** (common to every repo) + **project** (specific to this repo), wired to every coding agent through `AGENTS.md`.

## Layout

| Path | Layer | Purpose | Editable here? |
|---|---|---|---|
| `/AGENTS.md` | core | Universal agent entrypoint | No. Synced from core |
| `/CLAUDE.md`, `/GEMINI.md`, `/.agents/`, `/.claude/`, `/.cursor/`, `/.github/copilot-instructions.md`, `/.windsurfrules`, `/.devin/` | core | Tool adapters that point to AGENTS.md, plus SDD slash commands | No. Synced |
| `core/personas/` | core | Role definitions (base, enterprise-architect, product-owner, ddd-architect, security, backend, frontend, data, ai, reviewer, lead, qa) | No. Synced |
| `core/rules/` | core | Universal and architecture-conditional guardrails (blockers) | No. Synced |
| `core/standards/` | core | Coding standards (Java, Spring, Angular, MFE, Postgres, Kafka, REST, events, testing, security…) | No. Synced |
| `core/workflows/` | core | Spec-driven lifecycle and stage playbooks | No. Synced |
| `core/templates/` | core | Requirements, design, tasks, customer discovery, ADR and verification templates | No. Synced |
| `core/checklists/` | core | DoR, DoD, PR review, security review, spec review | No. Synced |
| `core/scripts/` | core | `agentkit.ps1`/`.sh`, `new-project.ps1`/`.sh`, `install.ps1`/`.sh`, `sync-core.ps1`/`.sh`, `validate.ps1`/`.sh`, `setup-cli.ps1`, `export-template.ps1` | No. Synced |
| `core/commands/` | core | Canonical tool-agnostic slash commands deployed to `.agents/workflows/` and `.claude/commands/` | No. Synced |
| `project/BASELINE.md` | project | Authoritative current state (**locked** once approved) | Human only |
| `project/project.yaml` | project | Profile, stage (`mvp`/`production`), stack, layout, commands, active personas/standards, and `not_applicable` rule declarations | Yes |
| `project/architecture/` | project | Project architecture docs (**locked** once approved) | Human only |
| `project/product/` | project | Product vision, MVP scope, buyer personas & discovery docs | Yes |
| `project/specifications/` | project | Module specs (`M01-*`, `M02-*`, …: requirements, design, tasks) | Yes, through the SDD workflow |
| `project/guides/` | project | How to apply the architecture and stack conventions | Yes |
| `project/personas/` | project | Project personas and overlays on core personas | Yes |
| `project/adr/` | project | Architecture decision records | Yes |
| `project/security/` | project | Security test suites and threat models | Yes |
| `project/rules/` | project | Project invariants | Yes, via ADR |

## Slash Commands (Antigravity `.agents/workflows`, Claude Code `.claude/commands`)

- Bootstrap a newly scaffolded repo: `/project-init`
- Spec-Driven Development lifecycle: `/spec-new` → `/spec-design` → `/spec-tasks` → `/spec-implement` → `/spec-verify` → `/spec-close`

## Recommended Architecture Reading Order

When documenting a multi-module system under `agentkit/project/architecture/`, follow a top-down dependency chain so no lower artifact contradicts a higher one:

`Vision → Principles → Capabilities → Bounded Contexts → Domain Model → Command Model → Event Model → Multi-Tenancy → Services → Database`

Dependency chain:
`Capability → Context → Aggregate → Command → Event → Service → Database → API → UI`

> Projects that do not need every layer (e.g., a CLI tool, library, or single-tenant API) should declare omitted top-level directories under `layout:` and omitted conditional rules under `rules.not_applicable:` in `agentkit/project/project.yaml`.

## Using AgentKit in Another Repo

```powershell
# scaffold a brand-new AgentKit-governed project repo
./agentkit/core/scripts/new-project.ps1 -Name my-project -Target D:\projects -Profile fullstack -Stage mvp

# install into an existing repo
./agentkit/core/scripts/install.ps1 -Target D:\projects\existing-repo

# later, pull core updates from your central AgentKit repo
./agentkit/core/scripts/sync-core.ps1 -Source https://github.com/<your-org>/agentkit.git

# check config, specs, links, and guardrails
./agentkit/core/scripts/validate.ps1
```
