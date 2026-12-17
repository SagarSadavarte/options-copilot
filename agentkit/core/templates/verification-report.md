---
status: Draft # Draft | In Review | Verified (Human only)
module: <module-id-and-name>
verified_by: <agent-or-human>
approved_by: ""
approved_at: ""
commit_sha: <git-sha>
---
# Verification Report: <Module Name>

## 1. Summary

- **Overall Verdict:** PASS / FAIL / PASS WITH NOTES
- **Spec Versions Verified:** `requirements.md` v`<x.y.z>`, `design.md` v`<x.y.z>`, `tasks.md` v`<x.y.z>`
- **Tasks Completed:** `<N>/<N>`

## 2. Automated Verification Commands

Record exact commands executed from `agentkit/project/project.yaml` and their outcomes.

| Check | Command | Exit Code | Result Summary |
|---|---|---|---|
| Build | `<build cmd>` | 0 | Clean build |
| Unit Tests | `<unit test cmd>` | 0 | `<X> passed, 0 failed` |
| Integration Tests | `<int test cmd>` | 0 | `<Y> passed, 0 failed` |
| Lint / Format | `<lint cmd>` | 0 | Zero errors |
| Security / Static Analysis | `<sec cmd>` | 0 | Zero high/critical findings |

## 3. Acceptance Criteria Traceability (`REQ → AC → Evidence`)

| `REQ` | `AC` | Verification Method | Evidence (Test / Command / File) | Result |
|---|---|---|---|---|
| `REQ-001` | `AC-001` | Unit + Integration Test | `OrderServiceTest#approvesValidOrder` | PASS |
| `REQ-001` | `AC-002` | Security Negative Test | `OrderTenantIsolationTest#blocksCrossTenantRead` | PASS |

## 4. NFR & Guardrail Verification

| Area | Rule / Standard | Verified? | Notes / Evidence |
|---|---|---|---|
| Spec & Scope Discipline | `CR-SDD-001`, `rule-scope-control.md` | Yes / No | ... |
| Domain & Events / Outbox | `rule-ddd-discipline.md`, `CR-EDA-001`, `CR-OUTBOX-001` | Yes / N/A | ... |
| Multi-Tenancy Isolation | `CR-TENANT-001` | Yes / N/A | ... |
| AI & RAG Boundaries | `CR-AI-001`, `CR-RAG-001` | Yes / N/A | ... |
| Secrets & Dependencies | `rule-secrets.md`, `rule-dependencies.md` | Yes / No | ... |

## 5. Checklist Results

- **Definition of Done (`checklists/definition-of-done.md`):** PASS / FAIL
- **PR Review (`checklists/pr-review.md`):** PASS / FAIL
- **Security Review (`checklists/security-review.md`):** PASS / FAIL

## 6. Defects Found

| Bug ID | Severity | Summary | Status |
|---|---|---|---|
| None | — | — | — |

## 7. Residual Risks & Follow-ups

Document any known non-blocking caveats, tech debt, or deferred items (must be explicitly accepted by human).

- None
