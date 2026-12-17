# Spec-Driven Development (SDD) Lifecycle

> Master workflow governing how every module moves from idea to verified, closed delivery in AgentKit.

## Overview

Spec-Driven Development makes the specification the single source of truth between humans and coding agents. No production code is written until requirements, design and tasks are explicitly reviewed and approved by a human.

Every module lives in `agentkit/project/specifications/<module>/` and moves through an optional discovery input plus six sequential stages:

0. **Customer Discovery (Optional)** (`core/templates/customer-discovery.md`) — capture target personas, customer interviews (`DISC-xxx`), validated hypotheses, and MVP scope implications that feed directly into `01-requirements.md` (`DISC-xxx` → `REQ-xxx`).
1. **Requirements** (`01-requirements.md`) — define *what* problem is solved, user stories (`REQ-xxx`), acceptance criteria (`AC-xxx`), NFRs, and security/tenancy constraints.
2. **Design** (`02-design.md`) — define *how* it fits the architecture: domain model, commands, events, APIs, data model, security, observability, failure modes, and testing strategy.
3. **Tasks** (`03-tasks.md`) — break the approved design into small, ordered, test-first tasks (`T-001`, `T-002`, …) traceable to `REQ-xxx` and `AC-xxx`.
4. **Implement** (`04-implement.md`) — execute **one task at a time** using strict TDD (red → green → refactor) with a commit per task.
5. **Verify** (`05-verify.md`) — verify all acceptance criteria, test suites, security checks, and Definition of Done, producing a verification report.
6. **Close** (`06-close.md`) — finalize documentation, ADRs, traceability, and module status, then mark the module closed.

If an approved spec needs to change mid-flight, follow [`change-request.md`](./change-request.md).

## Lifecycle Diagram

```mermaid
flowchart LR
    D["Draft"] -->|"Agent submits"| IR["In Review"]
    IR -->|"Changes requested"| D
    IR -->|"Human approves"| A["Approved"]
    A -->|"Hard Gate Passed"| IMP["Implementing"]
    IMP -->|"Spec gap found"| CR["Change Request"]
    CR -->|"Human approves amendment"| IMP
    IMP -->|"All tasks complete"| V["Verified"]
    V -->|"Defects found"| IMP
    V -->|"Human signs off"| C["Closed"]
```

## Status Model

| Status | Meaning | Who May Set It |
|---|---|---|
| `Draft` | Work in progress; not ready for review or implementation. | Human or Agent |
| `In Review` | Complete proposal awaiting human review and sign-off. | Human or Agent |
| `Approved` | Locked contract; ready for the next stage or implementation. | **Human ONLY** |
| `Implementing` | Active TDD execution against approved `tasks.md`. | Human or Agent (only after all 3 specs are `Approved`) |
| `Verified` | All tasks complete, automated checks green, `verification-report.md` signed off. | **Human ONLY** (Agent proposes `In Review`) |
| `Closed` | Module archived/merged, baseline/index updated, no open items. | **Human ONLY** |

## Hard Gates

1. **Approval Authority Gate:** Only a human may set `status: Approved` (or `Verified` / `Closed`), `approved_by`, or `approved_at`. Agents may only set `Draft` or `In Review`.
2. **Design Gate:** `design.md` cannot be finalized until `requirements.md` is `Approved`.
3. **Tasks Gate:** `tasks.md` cannot be finalized until `design.md` is `Approved`.
4. **Implementation Gate (`CR-SDD-001`):** Zero production code may be written unless `requirements.md`, `design.md`, and `tasks.md` **all** have `status: Approved` in their YAML front-matter.
5. **Change Control Gate:** If implementation uncovers a flaw or missing requirement, STOP coding and run `change-request.md`. Never silently edit an approved spec to match code.
6. **Verification Gate:** A module cannot move to `Closed` until `verification-report.md` confirms every `AC-xxx`, NFR, and checklist item in `checklists/definition-of-done.md` passes.

## Execution Mode (`mvp` vs. `production`)

`agentkit/project/project.yaml` declares the project's `stage` (`mvp` or `production`), which calibrates engineering ceremony without weakening safety:

- **Always Mandatory (both `mvp` and `production`):**
  - All core hard guardrails: multi-tenant isolation (`CR-TENANT-001`), zero hardcoded secrets, human spec approval (`CR-SDD-001`), scope control, and TDD (red → green → refactor) on core domain logic.
- **Allowed Deferrals in `stage: mvp`:**
  - Heavy enterprise ceremony—such as multi-service deployment infrastructure, mutation testing, and strict SonarQube quality gates—may be deferred by explicitly marking each deferred item `deferred-to-production` in `design.md` (with rationale and promotion criteria).
  - Unmarked items remain required; silent omission is not permitted. When the project promotes to `stage: production`, all `deferred-to-production` items must be resolved before release.

## Stage Playbooks

| Stage | Playbook | Primary Template | Primary Persona |
|---|---|---|---|
| 0. Customer Discovery (Optional) | — (feeds `01-requirements.md` via `DISC-xxx`) | `templates/customer-discovery.md` | `persona-product-owner.md` |
| 1. Requirements | [`01-requirements.md`](./01-requirements.md) | `templates/requirements.md` | `persona-product-owner.md` |
| 2. Design | [`02-design.md`](./02-design.md) | `templates/design.md` | `persona-ddd-architect.md` |
| 3. Tasks | [`03-tasks.md`](./03-tasks.md) | `templates/tasks.md` | Tech Lead / Architect |
| 4. Implement | [`04-implement.md`](./04-implement.md) | — (executes `tasks.md`) | Domain / Stack Engineer |
| 5. Verify | [`05-verify.md`](./05-verify.md) | `templates/verification-report.md` | QA / Security / Reviewer |
| 6. Close | [`06-close.md`](./06-close.md) | `templates/module-spec-index.md` | Tech Lead / Product Owner |
| Amendment | [`change-request.md`](./change-request.md) | `templates/adr.md` (if architectural) | Architect + Product Owner |
