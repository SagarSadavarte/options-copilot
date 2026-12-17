---
description: Bootstrap a newly scaffolded AgentKit project (project.yaml, BASELINE.md, product/, architecture/)
---
Read AGENTS.md and agentkit/INDEX.md first.

You are bootstrapping a newly created (or newly AgentKit-installed) repository so it is ready for Spec-Driven Development (`/spec-new`).

1. **Inspect current state:** Read `agentkit/project/project.yaml`, `agentkit/project/BASELINE.md`, and the top-level repository directories.
2. **Interview the human concisely** (in one short grouped set of questions) to fill any missing details:
   - **Mission & users:** What does this project do, and who is it for?
   - **Profile & stage:** Confirm `profile` (`fullstack`, `backend-api`, `frontend`, `ai-service`, `cli`, `library`) and `stage` (`mvp` or `production`).
   - **Stack & commands:** Exact language, frameworks, datastore/messaging (or `none`), and build/test/lint/run commands.
   - **What is NOT needed:** Which top-level directories (`backend/`, `frontend/`, `infra/`, `contracts/`) and conditional core rules (`CR-TENANT-001`, `CR-OUTBOX-001`, `CR-EDA-001`, `CR-AI-001`, `CR-RAG-001`, `CR-API-001`, `CR-DDD-001`) do **not** apply to this repo, and why? (Never disable non-negotiable universal rules: `CR-SEC-001`, `CR-SEC-002`, `CR-SDD-001`, `CR-SCOPE-001`, `CR-VERIFY-001`, `CR-TDD-001`, `CR-TDD-002`, `CR-GIT-001`, `CR-DEP-001`.)
   - **Initial roadmap:** First 1–3 modules (`M01-*`, …) to build.
3. **Update project files:**
   - Fill `agentkit/project/project.yaml` (`description`, `profile`, `stage`, `layout`, `stack`, `commands`, `standards.enabled`, `personas.active`, `rules.not_applicable` with explicit `reason`, and `modules`).
   - Draft `agentkit/project/BASELINE.md` (keep `status: Draft`, `locked: false` — only a human may approve and lock it).
   - Create starter `agentkit/project/product/vision.md` and `agentkit/project/architecture/01-overview.md` summarizing the answers.
4. **Validate:** Run `agentkit/core/scripts/validate.ps1` (or `validate.sh`) and fix any reported issues.
5. **Hand off:** Present a short summary for human review, remind the human to approve/lock `BASELINE.md` once ready, and suggest running `/spec-new` for the first module.
