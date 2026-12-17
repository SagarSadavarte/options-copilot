# Workflow 06: Close

> Stage 6 of the SDD lifecycle. Finalize documentation, update module status, and cleanly close the spec after human verification sign-off.

## Persona to Adopt

- Start from `agentkit/core/personas/persona-base.md`.
- Adopt Tech Lead / `persona-product-owner.md` (with human sign-off for locked files).

## Inputs

- Verified `verification-report.md` (`status: Verified`) for `<module>`.
- `requirements.md`, `design.md`, `tasks.md`, and `INDEX.md` in `agentkit/project/specifications/<module>/`.
- Any ADRs drafted during Stage 02 or Change Requests.
- `agentkit/project/project.yaml` and `agentkit/project/BASELINE.md`.

## Steps

1. **Verify Entry Gate:** Confirm `verification-report.md` has `status: Verified` signed off by a human and all tasks in `tasks.md` are checked off.
2. **Finalize Module Index:** Update `agentkit/project/specifications/<module>/INDEX.md` with final links, commit/PR references, ADR statuses, and verification report link.
3. **Finalize ADRs & Documentation:** Ensure any ADRs created for the module are updated to `Accepted` (by human) and user/API/operational docs match the delivered system (`standard-documentation.md`).
4. **Propose Project Metadata Updates:**
   - Update module status in `agentkit/project/project.yaml` (if permitted) or draft the exact diff for the human.
   - Draft proposed updates to `agentkit/project/BASELINE.md` for human approval (**never** edit `BASELINE.md` directly unless explicitly asked by the human).
5. **Confirm Clean Repository State:** Verify no temporary scratch files, untracked build artifacts, or stale branches remain.
6. **Request Final Closure:** Present the closure summary to the human so they can mark the module `status: Closed`.

## Outputs

- Updated `agentkit/project/specifications/<module>/INDEX.md`.
- Finalized documentation and ADR links.
- Proposed `BASELINE.md` / `project.yaml` status update for human approval.
- Closure summary confirming `checklists/definition-of-done.md`.

## Gate Checklist (Module Closed)

- [ ] `verification-report.md` is `Verified` by a human.
- [ ] `INDEX.md` reflects final links, ADRs, and status.
- [ ] Code is merged (or ready for final merge) with clean git history.
- [ ] `project.yaml` and `BASELINE.md` updates are approved/applied by a human.
- [ ] Human sets module status to `Closed`.
