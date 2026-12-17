# Definition of Ready (DoR)

> A module or task is ready to enter implementation (`04-implement.md`) **only** when every applicable item below is checked.

## Specification Gate (`CR-SDD-001`)

- [ ] `requirements.md` exists and has `status: Approved` set by a human.
- [ ] `design.md` exists and has `status: Approved` set by a human.
- [ ] `tasks.md` exists and has `status: Approved` set by a human.
- [ ] Zero blocking Open Questions remain in `requirements.md`.

## Requirements Quality

- [ ] Problem statement, Goals, and Non-Goals are explicit and unambiguous.
- [ ] Every requirement (`REQ-xxx`) has at least one testable `Given / When / Then` acceptance criterion (`AC-xxx`).
- [ ] Negative paths, validation rules, authorization roles, and multi-tenancy boundaries are specified.
- [ ] Non-functional requirements (latency, scale, retention, auditability) have concrete targets.

## Design & Architecture Readiness

- [ ] Design aligns with locked `agentkit/project/architecture/` and all core/project rules.
- [ ] Domain aggregates, commands, events, API contracts, and data schemas are defined.
- [ ] Every new external dependency is explicitly listed and justified in `design.md`.
- [ ] Significant architectural decisions have linked ADRs.
- [ ] Traceability from `REQ-xxx` → `design.md` → `T-xxx` is complete.

## Task & Environment Readiness

- [ ] Tasks (`T-001`, …) are ordered by dependency, small enough for one TDD cycle each, and define a test-first plan.
- [ ] Upstream module or infrastructure dependencies are available or stubbed with approved contracts.
- [ ] Build, test, and lint commands in `agentkit/project/project.yaml` work locally.
