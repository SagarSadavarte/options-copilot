# AgentKit — Architecture, Implementation & Usage Guide

> **Version:** `1.4.0`  
> **Purpose:** A reusable, tool-agnostic, Spec-Driven Development (SDD) governance framework for building software consistently across multiple AI coding agents (**Antigravity, Claude Code, Devin, Cursor, GitHub Copilot, Windsurf, OpenHands, Codex**).  
> **Audience:** Engineers, architects, and LLM reviewers evaluating AgentKit's design, guardrails, and operational workflow.

---

## 1. Problem Statement & Motivation

Teams and solo founders increasingly use **multiple AI coding agents** across multiple repositories (POCs, startups, enterprise products). Without a shared governance layer, three failure modes occur repeatedly:

1. **Tool Fragmentation & Rule Drift:** Instructions get duplicated across `CLAUDE.md`, `.cursor/rules`, `.github/copilot-instructions.md`, `.agents/`, and `.windsurfrules`, quickly drifting out of sync.
2. **Spec-less "Vibe Coding" & Scope Creep:** Coding agents jump straight into writing production code without approved requirements, architecture alignment, or acceptance criteria—hallucinating dependencies, violating bounded contexts, or leaking tenant data.
3. **Zero Reusability Across Projects:** Engineering standards, security rules, personas, and workflows get mixed with project-specific architecture, forcing teams to copy-paste and manually clean up docs for every new startup or POC.

**AgentKit** solves this by separating **universal engineering governance (`core/`)** from **project-specific context (`project/`)**, wiring every coding agent to a single root entrypoint (`AGENTS.md`), enforcing a **Spec-Driven Development (SDD) hard gate**, and shipping a lightweight **CLI (`agentkit`)** to scaffold, sync, and validate repositories.

---

## 2. High-Level Architecture

AgentKit is built on **Two Strict Layers + Thin Tool Adapters**:

```mermaid
flowchart TD
    CORE["Layer 1: agentkit/core/ (Reusable, 100% project-agnostic, versioned)"] --> ENTRY
    PROJ["Layer 2: agentkit/project/ (Repo-specific: BASELINE, architecture, specs, ADRs)"] --> ENTRY
    ENTRY["AGENTS.md (Single Source of Truth at repo root)"] --> A1["CLAUDE.md + .claude/commands/"]
    ENTRY --> A2[".agents/rules/ + .agents/workflows/ (Antigravity)"]
    ENTRY --> A3[".cursor/rules/agentkit.mdc (Cursor)"]
    ENTRY --> A4[".github/copilot-instructions.md (GitHub Copilot)"]
    ENTRY --> A5[".devin/knowledge.md · .windsurfrules · GEMINI.md"]
```

### Layer 1: `agentkit/core/` (Reusable Across All Projects)
- **Zero project-specific references** (verified by audit).
- Versioned via `core/VERSION` and `core/CHANGELOG.md`.
- **Read-only inside consuming project repos:** improvements are made once in the central `agent-kit` template repository and synced out to all projects via `agentkit sync` without touching `agentkit/project/`.

### Layer 2: `agentkit/project/` (Owned by Each Repository)
- Holds everything unique to the product: locked `BASELINE.md`, `project.yaml` (stack, commands, execution stage, active personas/standards), `architecture/`, `product/` (MVP scope & buyer personas), `rules/` (project invariants), `personas/` (domain personas & overlays on core personas), `guides/`, `adr/`, `security/`, and `specifications/`.

### Thin Tool Adapters (Repo Root)
- Because coding agents only auto-discover their configuration at the repository root, AgentKit places **tiny 3-line pointer files** (`CLAUDE.md`, `GEMINI.md`, `.agents/rules/agentkit.md`, `.cursor/rules/agentkit.mdc`, `.github/copilot-instructions.md`, `.devin/knowledge.md`, `.windsurfrules`) at the root.
- Every adapter simply instructs the agent: *"Read `AGENTS.md` at the repo root and follow its reading order, precedence rules, and spec-driven gate."*
- **Zero duplicated rules** → zero drift between tools.

---

## 3. Repository Structure

```text
<project-repo>/
├── AGENTS.md                           # Universal entrypoint (single source of truth)
├── CLAUDE.md                           # Pointer -> AGENTS.md
├── GEMINI.md                           # Pointer -> AGENTS.md
├── .windsurfrules                      # Pointer -> AGENTS.md
├── .github/copilot-instructions.md     # Pointer -> AGENTS.md
├── .devin/knowledge.md                 # Pointer -> AGENTS.md
├── .cursor/rules/agentkit.mdc          # Pointer -> AGENTS.md (alwaysApply: true)
├── .agents/
│   ├── rules/agentkit.md               # Antigravity pointer -> AGENTS.md
│   └── workflows/spec-*.md             # SDD slash commands (deployed from core/commands/)
├── .claude/
│   └── commands/spec-*.md              # SDD slash commands (deployed from core/commands/)
├── agentkit/
│   ├── INDEX.md                        # Repository map & reading order
│   ├── core/                           # LAYER 1: Reusable, project-agnostic (v1.4.0)
│   │   ├── VERSION                     # Semantic version (1.4.0)
│   │   ├── CHANGELOG.md
│   │   ├── OVERVIEW.md                 # This document
│   │   ├── personas/                   # 12 role definitions (base, architect, PO, DDD, security, BE, FE, data, AI, reviewer, lead, QA)
│   │   ├── rules/                      # 17 universal guardrails (blockers & major rules, incl. opt-in Dashboard Shell rule)
│   │   ├── standards/                  # 18 coding & security standards (Java, Spring, Angular, MFE, Dashboard Shell, Postgres, Kafka, REST, Events, Testing, OWASP, AI Security, SonarQube, Observability, Git, Docs)
│   │   ├── workflows/                  # 9 SDD & scaffolding playbooks (Stage 0 -> Stage 6, change-request, scaffold-dashboard-shell)
│   │   ├── templates/                  # 9 markdown templates (customer-discovery, requirements, design, tasks, ui-shell-spec, adr, module-spec-index, bug-report, verification-report)
│   │   ├── checklists/                 # 6 gate checklists (DoR, DoD, PR review, security review, spec review, dashboard-shell)
│   │   ├── commands/                   # 8 canonical slash commands (/project-init, /spec-new..close, /shell) deployed to .agents/workflows & .claude/commands
│   │   └── scripts/                    # Cross-platform CLI (PowerShell 5.1+ & Bash): agentkit, new-project (--ui-shell), install, sync-core, validate, setup-cli, export-template
│   └── project/                        # LAYER 2: Project-specific context
│       ├── BASELINE.md                 # Authoritative current state (locked; human-edited)
│       ├── project.yaml                # Stack, commands, stage (mvp|production), active personas/standards, module statuses
│       ├── architecture/               # Locked architecture docs
│       ├── product/                    # MVP scope, buyer personas, discovery logs
│       ├── rules/                      # Project-specific invariants
│       ├── personas/                   # Project personas & overlays extending core personas
│       ├── guides/                     # Implementation guides
│       ├── adr/                        # Architecture Decision Records (MADR)
│       ├── security/                   # Project security test suites
│       └── specifications/             # Module specs (M01-*, M02-*, ...) each with requirements.md, design.md, tasks.md
├── backend/                            # Application backend code (same level as agentkit/)
├── frontend/                           # Application frontend code
├── infra/                              # Local & deployment infrastructure
└── contracts/                          # API (OpenAPI) & Event (JSON Schema) contracts
```

---

## 4. Governance Model: Reading Order & Precedence

### Mandatory Reading Order (`AGENTS.md`)
Before taking action, every agent reads in deterministic order:
1. `agentkit/project/BASELINE.md` (authoritative current state)
2. `agentkit/INDEX.md` (map of everything)
3. `agentkit/project/project.yaml` (stack, commands, `stage: mvp | production`, active standards/personas)
4. `agentkit/core/rules/` (universal guardrails)
5. `agentkit/project/rules/` (project invariants)
6. The active module spec in `agentkit/project/specifications/<module>/`
7. Relevant `agentkit/core/standards/` and `agentkit/project/guides/`
8. Active role persona (`persona-base.md` + task-specific persona + project overlay if present)

### Conflict Precedence (Highest First)
1. **Core Rules** (security, secrets, SDD hard gate, scope control) — *never overridden*
2. **Project Rules & Locked Architecture** (`agentkit/project/architecture/**`, `BASELINE.md`)
3. **Approved Module Specification** (`requirements.md`, `design.md`, `tasks.md`)
4. **Core Standards**, then project overrides in `project.yaml`
5. **Guides & Personas**

> **Conflict Rule:** If two sources conflict, the agent **MUST STOP and ask the human**. It never guesses or silently picks one.

---

## 5. Spec-Driven Development (SDD) Lifecycle & Hard Gates

AgentKit enforces a 6-stage lifecycle (plus an optional Stage 0 for greenfield/startup customer discovery):

```mermaid
flowchart LR
    S0["0. Discovery (Optional)"] --> S1["1. Requirements (/spec-new)"]
    S1 --> S2["2. Design (/spec-design)"]
    S2 --> S3["3. Tasks (/spec-tasks)"]
    S3 --> S4["4. Implement TDD (/spec-implement)"]
    S4 --> S5["5. Verify (/spec-verify)"]
    S5 --> S6["6. Close (/spec-close)"]
```

### Hard Gate Enforcement
- Every spec file (`requirements.md`, `design.md`, `tasks.md`) carries YAML front-matter with `status: Draft | In Review | Approved | Implementing | Verified | Closed`.
- **Only a human may set `status: Approved`.** Agents may only propose `status: In Review`.
- **No production code may be written** unless all three spec files for the module have `status: Approved`.
- During Stage 4 (`/spec-implement`), agents implement **one task (`T-xxx`) at a time**, strictly following **TDD (Red → Green → Refactor)**, ticking off the task in `tasks.md`, and referencing the task ID in commits.
- If implementation reveals a spec flaw, the agent stops, updates the spec via `change-request.md`, sets it back to `In Review`, and asks the human.

### Execution Modes: `mvp` vs. `production`
Configured via `stage: mvp | production` in `project.yaml`:
- **`mvp` mode** (for solo founders, POCs, and early demos): Keeps all **hard guardrails** mandatory (tenant isolation, no hardcoded secrets, spec approval, TDD on core domain logic), while allowing heavy enterprise ceremony (e.g., full multi-cluster deployment topologies, mutation testing, strict SonarQube gates) to be explicitly tagged `deferred-to-production` in `design.md`.
- **`production` mode**: Full standards, contract suites, security reviews, and quality gates enforced.

---

## 6. How It Is Implemented

### 6.1 Core Components (`agentkit/core/`)
- **12 Personas (`core/personas/`):** Structured consistently with *Role, Mission, Must Read, Responsibilities, Decision Authority, Must Never, Checklist Before Finishing, Handoffs, and SDD Responsibilities*. Project-specific details are never placed in core personas; they live in `project/personas/overlay-<name>.md`.
- **17 Rules (`core/rules/`):** Machine-readable front-matter (`id`, `severity: blocker|major`, `applies_to`) covering SDD, TDD, Red-Green-Refactor, Security, Secrets, Scope Control, No Hallucination, Dependencies, Git Hygiene, DDD Discipline, Event-Driven Design, API-First, Outbox Pattern, Multi-Tenancy, AI Boundaries (*AI Explains, Deterministic Engines Calculate*), RAG Isolation, and opt-in Dashboard Shell enforcement (`CR-UISHELL-001`).
- **18 Standards (`core/standards/`):** Concrete numbered `MUST`/`SHOULD` rules with GOOD/BAD code examples and tooling enforcement (Java 21, Spring Boot 3.x, Angular 17+, Micro-Frontend/Shell, Dashboard Shell `CS-UISHELL-001`, PostgreSQL, Kafka, REST/RFC 9457, Events, Testing, OWASP Top 10 / API Top 10 / DB Security / AI Security, SonarQube, Observability, Git, Documentation).
- **8 Canonical Slash Commands (`core/commands/`):** `/project-init`, `/spec-new`, `/spec-design`, `/spec-tasks`, `/spec-implement`, `/spec-verify`, `/spec-close`, and `/shell` stored once in `core/commands/` and deployed to `.agents/workflows/` and `.claude/commands/` by the installer/syncer.

### 6.2 CLI & Automation Tooling (`agentkit/core/scripts/`)
Implemented in both **PowerShell 5.1+ (`.ps1`)** and **Bash (`.sh`)** with zero external runtime dependencies:

| Command | Script | What It Does |
|---|---|---|
| `agentkit new <name> [dir]` | `new-project.ps1/.sh` | Scaffolds a brand-new project repo with a single `agentkit/` folder, root adapters, `backend/`, `frontend/`, `infra/`, `contracts/`, `README.md`, and `.gitignore`, substituting `<name>` into starter `BASELINE.md` and `project.yaml`. |
| `agentkit install <dir>` | `install.ps1/.sh` | Installs `agentkit/core/`, `INDEX.md`, `AGENTS.md`, and all tool adapters into an existing repo; scaffolds `agentkit/project/` only if absent (never overwrites existing project files). |
| `agentkit sync <source>` | `sync-core.ps1/.sh` | Pulls updated `core/`, `AGENTS.md`, and adapters from a local path or Git URL (shallow clone), backs up replaced files to `.agentkit-backup/<timestamp>`, prints `VERSION` old → new, and **never touches `agentkit/project/`**. |
| `agentkit validate [dir]` | `validate.ps1/.sh` | Automated governance linter (CI-ready, exits non-zero on failure): checks required files, validates YAML `status:` front-matter across `specifications/*/`, enforces SDD hard gates (blocks `tasks.md: Implementing` if `requirements.md`/`design.md` are not `Approved`), checks required sections (`Acceptance Criteria`, `Traceability`/`Security`), verifies all relative markdown links resolve, and runs a hardcoded-secret scanner. |
| `setup-cli.ps1` | `setup-cli.ps1` | Registers a global `agentkit` function in the user's PowerShell `$PROFILE` so `agentkit` works from any terminal. |
| `export-template.ps1` | `export-template.ps1` | Exports a clean, standalone GitHub Template repository (zero project-specific files) and runs `validate.ps1` on it. |

---

## 7. How It Is Supposed to Be Used

### Starting a New POC or Startup
1. **Create repo** via GitHub **"Use this template"** on `agent-kit` OR locally:
   ```powershell
   agentkit new my-new-poc D:\projects
   ```
2. **Initialize project context (5 minutes):**
   - Fill `agentkit/project/BASELINE.md` (vision, scope, non-goals).
   - Configure `agentkit/project/project.yaml` (`stage: mvp`, stack, commands).
3. **Run the SDD loop in any coding agent:**
   - `/spec-new` → review & set `status: Approved`
   - `/spec-design` → review & set `status: Approved`
   - `/spec-tasks` → review & set `status: Approved`
   - `/spec-implement` (one TDD task at a time)
   - `/spec-verify` + `agentkit validate`
   - `/spec-close`
4. **Sync framework improvements over time:**
   ```powershell
   agentkit sync https://github.com/<org>/agent-kit.git
   ```

---

## 8. Key Features & Advantages

| Feature | Practical Advantage |
|---|---|
| **Single Source of Truth (`AGENTS.md`) + Thin Adapters** | Switch freely between Antigravity, Claude Code, Cursor, Devin, and Copilot with identical behavior and zero instruction drift. |
| **Strict Core vs. Project Separation** | Build governance once; reuse across banking platforms, SaaS products, AI copilots, trading tools, and weekend POCs. Update all repos via `agentkit sync`. |
| **Human-in-the-Loop SDD Hard Gate** | Eliminates premature coding and architectural drift; agents cannot write code until requirements, design, and tasks are explicitly approved by a human. |
| **Executable Validator (`validate.ps1/.sh`)** | Moves governance beyond "prompt hope" into deterministic CI/local checks (status gates, required sections, broken links, secret leaks). |
| **MVP vs. Production Execution Mode** | Lets solo founders ship demos fast without disabling security/tenancy/TDD guardrails or drowning in enterprise ceremony. |
| **Zero External CLI Dependencies** | Pure PowerShell / Bash scripts + plain Markdown/YAML — no npm/Python/binary lock-in, easy to audit, works offline and in any CI pipeline. |
| **Persona Overlays & Locked Paths** | Core personas stay generic while project overlays inject domain knowledge; `locked_paths` protects approved architecture from accidental agent rewrites. |

---

## 9. Known Trade-offs & Current Limitations (For Honest Review)

1. **Prompt-Level vs. Runtime Enforcement:** While `validate.ps1` checks spec status gates, links, and secrets, rules like *"never edit `locked_paths`"* or *"follow TDD Red → Green → Refactor"* rely primarily on agent compliance unless paired with Git pre-commit hooks / CI branch protection / ArchUnit tests.
2. **Context Window Budget:** Having 12 personas, 16 rules, and 17 standards is comprehensive, but if an agent eagerly loads *all* files instead of only relevant ones (selective loading per `project.yaml`), it can burn context tokens.
3. **Root Directory Clutter:** Supporting 7 coding tools requires 7 adapter files/folders at the repository root (`.agents/`, `.claude/`, `.cursor/`, `.devin/`, `.github/`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.windsurfrules`). This is dictated by tool auto-discovery conventions.
4. **Copy-Sync Distribution Model:** `agentkit sync` uses file replacement (with timestamped backup) rather than a Git submodule or package manager. This is intentionally simpler and works reliably with cloud agents like Devin, at the cost of manual sync triggers.

---

## 10. Suggested Review Questions for Copilot / Peer Reviewers

If you are reviewing this document as an LLM or staff engineer, please critique:

1. **Context Window Efficiency:** Is the reading order in `AGENTS.md` lean enough, or should we introduce an explicit *lazy-loading routing table* (e.g., "only load `standard-kafka.md` when touching messaging code") to reduce token usage?
2. **Enforcement Gaps:** Which governance rules currently rely on agent obedience that should be promoted to deterministic checks in `validate.ps1` or Git hooks (e.g., verifying `locked_paths` weren't modified in `git diff`, checking commit messages for `T-xxx` task IDs)?
3. **Core vs. Project Boundaries:** Are any of the 16 core rules or 17 standards (e.g., `rule-outbox-pattern.md`, `rule-ddd-discipline.md`, `standard-kafka.md`) too opinionated for `core/` and better modeled as opt-in profiles/packs?
4. **SDD Ceremony vs. Speed:** In `stage: mvp`, is requiring 3 separate approved files (`requirements.md`, `design.md`, `tasks.md`) optimal, or would a single-file `lite-spec.md` option improve velocity for small POCs and bug fixes?
5. **Missing Capabilities:** What critical pieces are missing for multi-agent workflows (e.g., agent handoff state, evals/benchmarks for prompt regressions, CI GitHub Actions workflow bundled in the template)?
