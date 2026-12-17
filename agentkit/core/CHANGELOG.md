# AgentKit Core Changelog

All notable changes to `agentkit/core/` are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [1.4.0] - 2026-12-16

### Added
- **Dashboard Shell Pack (Opt-In UI Architecture):**
  - `core/standards/ui-dashboard-shell.md` (`CS-UISHELL-001`): Standard for layout frame, config-driven sidebar (`MenuItem[]`), header/titlebar, auth & session, `canMatch` entitlements, runtime module federation, landing dispatcher, and a11y/CSS-variable theming.
  - `core/rules/ui-shell-required.md` (`CR-UISHELL-001`): Requires all authenticated UI to live inside the Dashboard Shell when `agentkit/project/config/ui-shell.json` has `"enabled": true`.
  - `core/templates/ui-shell-spec.md`, `core/workflows/scaffold-dashboard-shell.md`, `core/checklists/dashboard-shell.md`, and `/shell` slash command (`core/commands/shell.md`).
  - `core/scripts/templates/project/ui-shell.json` starter config + `-UiShell` / `--ui-shell` flag in `agentkit new` (`new-project.ps1/.sh`, `agentkit.ps1/.sh`).
  - Automated `ui-shell.json` validation in `validate.ps1` and `validate.sh` (valid JSON, boolean `enabled`, non-empty string `requiredFeature`, unique menu routes).
  - `core/OVERVIEW.md`: Self-contained architecture & review guide.

## [1.3.0] - 2026-12-15

### Added
- **Project Profiles & `not_applicable` Declarations:** Added `profile` (`fullstack`, `backend-api`, `frontend`, `ai-service`, `cli`, `library`), `stage` (`mvp` | `production`), `layout`, and `rules.not_applicable` (with mandatory `reason`) to `project.yaml`.
- **Day-1 Project Scaffolding (`new-project.ps1` / `new-project.sh` / `agentkit` CLI):** Added `-Profile`/`--profile`, `-Stage`/`--stage`, `-Stack`/`--stack`, and `-NoGit`/`--no-git` flags; auto-scaffolds `.github/workflows/agentkit-validate.yml`, `.env.example`, profile-tailored directories, stack-appropriate standards/personas, and optional `git init -b main` + initial commit.
- **`/project-init` Slash Command:** Added canonical `agentkit/core/commands/project-init.md` (and `.agents/workflows/` + `.claude/commands/` adapters) to interactively bootstrap `project.yaml`, `BASELINE.md`, and starter `product/` + `architecture/` docs in newly scaffolded repositories.
- **Expanded Validation (`validate.ps1` / `validate.sh`):** Added checks for `project.yaml` config integrity (valid `profile` and `stage`, existing `standards.enabled` and `personas.active` paths, `agentkit_version` drift warning, placeholder warnings when implementing, and `rules.not_applicable` guardrails preventing disabling non-negotiable universal rules or omitting reasons).

### Changed
- **Project-Agnostic `INDEX.md` & Clean `README.md`:** Removed leftover project-specific references from `agentkit/INDEX.md`, fixed UTF-8 encoding in `README.md`, and updated `sync-core` to warn when `project.yaml` `agentkit_version` drifts from `agentkit/core/VERSION`.
- **Scripts Documentation:** Updated `agentkit/core/scripts/README.md` to document `agentkit.ps1`/`.sh`, `setup-cli.ps1`, `export-template.ps1`, and the new scaffolding flags.

## [1.2.0] - 2026-12-15

### Added
- **Self-Contained Core Layout (`agentkit/core/`):** Consolidated `scripts/` (moved from `agentkit/tools/`) and `commands/` (canonical tool-agnostic SDD slash commands with `core/commands/README.md`) inside `agentkit/core/` so Core is 100% self-contained (`personas/`, `rules/`, `standards/`, `workflows/`, `templates/`, `checklists/`, `scripts/`, `commands/`).
- **Project-Agnostic Enterprise Architect Persona (`core/personas/persona-enterprise-architect.md`):** Added reusable core Enterprise Architect persona aligned to the 9-section canonical persona format including `SDD Responsibilities`.

### Changed
- **Specifications Directory Naming:** Standardized module specification paths from `agentkit/project/specs/` to `agentkit/project/specifications/` across `AGENTS.md`, `agentkit/INDEX.md`, SDD workflows (`core/workflows/*.md`), and canonical slash commands (`spec-new.md`).
- **Script Paths:** Updated all references from `agentkit/tools/` to `agentkit/core/scripts/` and documented `new-project.ps1` for bootstrapping new repositories.

## [1.1.0] - 2026-12-15

### Added
- **MFE & Shell Standard (`core/standards/standard-mfe.md`):** Project-agnostic Micro-Frontend and Shell architecture standard (`CS-MFE-001`) covering Shell responsibilities, Remote MFE responsibilities, strict cross-MFE boundary rules, examples, and tooling enforcement.
- **Customer Discovery Template (`core/templates/customer-discovery.md`):** Optional Stage 0 discovery and customer interview log (`DISC-xxx` → `REQ-xxx`) with target personas, validated hypotheses vs. open assumptions, and MVP scope implications.

### Changed
- **SDD Lifecycle (`core/workflows/sdd-lifecycle.md`):** Added optional Stage 0 (Customer Discovery) feeding `DISC-xxx` into `01-requirements.md`, and added **Execution Mode (`mvp` vs. `production`)** allowing `stage: mvp` projects to mark enterprise ceremony `deferred-to-production` in `design.md` while keeping all hard guardrails mandatory.

## [1.0.0] - 2026-12-15

### Added
- **Core Rules (`core/rules/`):** Spec-driven gate, TDD & red-green-refactor discipline, scope control, no-hallucination, secrets, security, dependencies, git hygiene, API-first, DDD discipline, event-driven design, transactional outbox (`CR-OUTBOX-001`), multi-tenancy isolation (`CR-TENANT-001`), AI boundaries (`CR-AI-001`), and RAG isolation (`CR-RAG-001`).
- **SDD Workflows (`core/workflows/`):** Master `sdd-lifecycle.md` plus stage playbooks `01-requirements.md` through `06-close.md` and `change-request.md`.
- **Templates (`core/templates/`):** `requirements.md`, `design.md`, `tasks.md`, `adr.md` (MADR), `module-spec-index.md`, `bug-report.md`, and `verification-report.md`.
- **Checklists (`core/checklists/`):** `definition-of-ready.md`, `definition-of-done.md`, `pr-review.md`, `security-review.md`, and `spec-review.md`.
- **Personas & Standards:** Reusable core personas and technology/engineering standards under `core/personas/` and `core/standards/`.
- **Versioning:** Added `core/VERSION` (`1.0.0`) and `core/CHANGELOG.md`.
