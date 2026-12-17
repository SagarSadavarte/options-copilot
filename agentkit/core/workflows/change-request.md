# Workflow: Change Request

> How to amend an approved specification (`requirements.md`, `design.md`, or `tasks.md`) safely without violating `CR-SDD-001`.

## Persona to Adopt

- Start from `agentkit/core/personas/persona-base.md`.
- Adopt `persona-product-owner.md` (if requirements change) and/or `persona-ddd-architect.md` (if design or tasks change).

## When to Trigger

Trigger this workflow whenever any of the following occurs after a spec is `Approved`:
- Implementation reveals an ambiguity, contradiction, or infeasible assumption in the spec.
- A new edge case, security constraint, or dependency is discovered.
- Stakeholders request a scope addition, removal, or behavior change.
- An emergency production hotfix requires deviating from the current spec.

## Inputs

- The approved spec files in `agentkit/project/specifications/<module>/`.
- Description of the gap, defect, or requested change.
- Impacted code/tests (if implementation is already in progress).

## Standard Path Steps

1. **Stop Production Coding:** Immediately pause implementation on the affected task(s). Do not write workarounds that contradict the approved spec.
2. **Assess Impact:** Identify which artifacts are affected:
   - Behavior/scope change → `requirements.md`, `design.md`, `tasks.md`
   - Technical/API/schema/dependency change → `design.md`, `tasks.md` (and an ADR via `templates/adr.md` if architectural)
   - Task breakdown/sequencing only → `tasks.md`
3. **Draft the Amendment:**
   - Edit the affected spec file(s) with the proposed changes.
   - Increment the minor/patch `version` in front-matter and add a brief Change Log entry explaining *what* changed and *why*.
   - Update traceability tables (`REQ → AC → Design → Task`).
   - Change the edited spec file(s) front-matter from `status: Approved` to `status: In Review`.
4. **Request Human Approval:** Present a concise diff summary (reason, affected IDs, risk/impact, new dependencies if any) to the human.
5. **Resume Only After Re-Approval:** Wait until the human sets `status: Approved` on every amended spec file. Then resume Stage 04 (`04-implement.md`).

## Expedited Path (Emergency Hotfixes Only)

1. Obtain explicit human authorization to apply an emergency hotfix before updating the spec.
2. Implement the minimal fix using TDD (`rule-red-green-refactor.md`) and link the incident/ticket ID in the commit.
3. Within **one working day**, complete Steps 2–4 of the Standard Path so `requirements.md`, `design.md`, `tasks.md`, and `verification-report.md` accurately reflect production reality.

## Outputs

- Amended spec file(s) with bumped `version`, Change Log entry, and `status: In Review`.
- ADR (if architectural impact) in `agentkit/project/adr/`.

## Gate Checklist (Resume Implementation)

- [ ] Reason and impact of the change are documented in the spec Change Log.
- [ ] All affected downstream specs (`requirements → design → tasks`) are synchronized.
- [ ] Traceability links remain complete with no orphaned IDs.
- [ ] Human has re-approved every modified spec file (`status: Approved`).
