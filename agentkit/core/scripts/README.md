# AgentKit Scripts

Automation scripts for bootstrapping new projects, installing AgentKit into existing repositories, syncing core updates, and validating repository hygiene. Both Windows PowerShell (5.1+) and Bash equivalents are provided.

## Contents

| File | Description |
|---|---|
| [agentkit.ps1](agentkit.ps1) / [agentkit.sh](agentkit.sh) | Unified CLI wrapper (`agentkit new`, `install`, `sync`, `validate`, `version`, `help`). |
| [new-project.ps1](new-project.ps1) / [new-project.sh](new-project.sh) | Create a brand-new AgentKit-enabled project repository (`<Target>/<Name>/`) with profile-based directories (`fullstack`, `backend-api`, `frontend`, `ai-service`, `cli`, `library`), stack presets, CI validation workflow, `.env.example`, `README.md`, `.gitignore`, and optional `git init`. |
| [install.ps1](install.ps1) / [install.sh](install.sh) | Install `agentkit/core`, `agentkit/INDEX.md`, `AGENTS.md`, and all agent adapters (`.agents/`, `.claude/`, `.cursor/`, `.github/`, `.devin/`, `.windsurfrules`, `CLAUDE.md`, `GEMINI.md`) into an existing repository and scaffold `agentkit/project/` (never overwrites existing project files). |
| [sync-core.ps1](sync-core.ps1) / [sync-core.sh](sync-core.sh) | Pull updated `agentkit/core`, `agentkit/INDEX.md`, `AGENTS.md`, and all tool adapters from a central AgentKit repository (local path or git URL) with automatic timestamped backup. Never touches `agentkit/project/`. |
| [validate.ps1](validate.ps1) / [validate.sh](validate.sh) | Validate required core/project files, `project.yaml` config/references/rule guardrails, spec front-matter statuses under `agentkit/project/specifications/*/`, SDD hard gates, required spec sections, relative markdown links under `agentkit/`, and hardcoded secret hygiene. |
| [setup-cli.ps1](setup-cli.ps1) | Install the global `agentkit` PowerShell function into `$PROFILE`. |
| [export-template.ps1](export-template.ps1) | Export a clean standalone GitHub Template repository (zero project-specific files) and validate it. |
| [common.ps1](common.ps1) | Shared PowerShell helper functions and adapter path lists sourced by `new-project.ps1`, `install.ps1`, and `sync-core.ps1`. |
| [templates/project/](templates/project/) | Starter templates (`BASELINE.md`, `project.yaml`, `specs-README.md`) used when scaffolding `agentkit/project/`. |

---

## Usage Examples

### 1. Create a Brand-New Project (`new-project`)

Creates `<Target>/<Name>/` with `agentkit/`, profile-appropriate engineering directories, all tool adapters, `.github/workflows/agentkit-validate.yml`, `.env.example`, `README.md`, `.gitignore`, and optional `git init -b main`.

**PowerShell (Windows):**
```powershell
# Default (fullstack, mvp, custom stack)
.\agentkit\core\scripts\new-project.ps1 -Name options-copilot -Target D:\projects

# Tailored profile, stage, and stack
.\agentkit\core\scripts\new-project.ps1 -Name billing-api -Target D:\projects -Profile backend-api -Stage mvp -Stack java-spring
```

**Bash (Linux / macOS / Git Bash):**
```bash
./agentkit/core/scripts/new-project.sh --name billing-api --target /path/to/projects --profile backend-api --stage mvp --stack java-spring
```

Supported flags:
- `-Profile` / `--profile`: `fullstack` (default), `backend-api`, `frontend`, `ai-service`, `cli`, `library`
- `-Stage` / `--stage`: `mvp` (default), `production`
- `-Stack` / `--stack`: `custom` (default), `java-spring`, `java-angular`, `ts-node`, `angular`, `python`
- `-NoGit` / `--no-git`: skip `git init` and initial commit

Next steps after creation:
1. Run `/project-init` to interactively populate `project.yaml`, `BASELINE.md`, `product/`, and `architecture/`
2. Run `/spec-new` to create your first module spec in `agentkit/project/specifications/`
3. Build via TDD and verify with `validate`

---

### 2. Install AgentKit into an Existing Repository (`install`)

**PowerShell (Windows):**
```powershell
.\agentkit\core\scripts\install.ps1 -Target C:\src\my-service
# Overwrite existing core/adapters (agentkit/project/ is still never overwritten):
.\agentkit\core\scripts\install.ps1 -Target C:\src\my-service -Force
```

**Bash (Linux / macOS / Git Bash):**
```bash
./agentkit/core/scripts/install.sh /path/to/my-service
# Overwrite existing core/adapters:
./agentkit/core/scripts/install.sh /path/to/my-service --force
```

---

### 3. Sync Core Updates from the Central AgentKit Repo (`sync-core`)

Pulls the latest `agentkit/core`, `agentkit/INDEX.md`, `AGENTS.md`, and all tool adapters (`.agents/workflows` and `.claude/commands` are synced from `agentkit/core/commands`). Existing files are backed up first to `.agentkit-backup/<YYYYMMDD-HHMMSS>/`. `agentkit/project/` is never modified (and you are reminded if `project.yaml`'s `agentkit_version` drifted).

**PowerShell:**
```powershell
.\agentkit\core\scripts\sync-core.ps1 -Source https://github.com/acme/agentkit.git
.\agentkit\core\scripts\sync-core.ps1 -Source C:\src\agentkit -Repo C:\src\my-service
```

**Bash:**
```bash
./agentkit/core/scripts/sync-core.sh https://github.com/acme/agentkit.git
./agentkit/core/scripts/sync-core.sh /path/to/agentkit --repo /path/to/my-service
```

---

### 4. Validate Repository Hygiene & Spec Gates (`validate`)

Checks:
1. Required files exist (`AGENTS.md`, `agentkit/INDEX.md`, `agentkit/core/VERSION`, `agentkit/project/BASELINE.md`, `agentkit/project/project.yaml`).
2. `project.yaml` integrity: valid `profile` and `stage`, existing `standards.enabled` / `personas.active` / `personas.base` paths, `agentkit_version` drift warning, and `rules.not_applicable` guardrails (requires non-empty `reason`; blocks disabling non-negotiable universal rules).
3. Every spec file under `agentkit/project/specifications/*/` (`requirements.md`, `design.md`, `tasks.md`, `README.md`) has YAML front-matter `status:` in `{Draft, In Review, Approved, Implementing, Verified, Closed, Not Started}`.
4. **Hard gate:** `tasks.md` cannot be `Implementing` unless both `requirements.md` and `design.md` have `status: Approved` (also warns if `project.yaml` still has starter placeholders).
5. Required headings: `Acceptance Criteria` in `requirements.md`, and `Traceability` or `Security` in `design.md`.
6. All relative markdown links under `agentkit/` resolve to existing files or directories.
7. Repository scan for likely hardcoded secrets.

Exits `0` on pass, `1` on errors (suitable for CI and pre-commit hooks).
