# options-copilot

Repository managed with **AgentKit** (Spec-Driven Development) — profile: `fullstack`, stage: `mvp`.

## Structure

- `agentkit/` — AgentKit core standards/workflows/scripts and project specifications
- `backend/`
- `frontend/`
- `infra/`
- `contracts/`

> Any unused areas or architecture-conditional rules are declared explicitly under `layout:` and `rules.not_applicable:` in `agentkit/project/project.yaml`.

## Getting Started

1. Read `AGENTS.md` and `agentkit/INDEX.md`.
2. Open the repo in your coding agent and run `/project-init` to populate `agentkit/project/BASELINE.md`, `agentkit/project/project.yaml`, and starter `product/` + `architecture/` docs.
3. Run `/spec-new` to create your first module specification.
4. Validate the repository:

```powershell
.\agentkit\core\scripts\validate.ps1
```