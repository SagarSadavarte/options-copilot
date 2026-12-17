# Specification Review Checklist

> Run before setting any spec (`requirements.md`, `design.md`, or `tasks.md`) to `status: In Review` for human approval.

## Common (All Spec Files)
- [ ] YAML front-matter is valid (`status`, `module`, `owner`, `version`) and `status` is NOT set to `Approved` by an agent.
- [ ] No invented files, APIs, libraries, or unverified facts (`rule-no-hallucination.md`).
- [ ] No contradictions with `agentkit/project/BASELINE.md`, locked `project/architecture/`, or core/project rules.
- [ ] Clear, concise writing free of ambiguity and placeholder text (`TODO`, `<fill me>`).

## Requirements (`requirements.md`)
- [ ] Problem, Goals, and explicit Non-Goals are clearly separated.
- [ ] All human and system personas/roles are identified.
- [ ] Every `REQ-xxx` is atomic, prioritized, and mapped to at least one `Given / When / Then` `AC-xxx`.
- [ ] Error paths, edge cases, NFRs, security, RBAC, and multi-tenancy (`CR-TENANT-001`) are covered.
- [ ] Open Questions are surfaced explicitly for human resolution.

## Design (`design.md`)
- [ ] `requirements.md` is already `status: Approved`.
- [ ] Architecture fit, bounded context, components, domain aggregates, commands, and events are explicitly modeled.
- [ ] API contracts (OpenAPI sketch) and event schemas/outbox usage (`CR-API-001`, `CR-EDA-001`, `CR-OUTBOX-001`) are defined.
- [ ] Data model includes indexes, migrations, tenant scoping/RLS, and cache/storage key formats.
- [ ] Security, observability, failure modes, and testing strategy are concrete.
- [ ] Every new dependency is listed with justification (`rule-dependencies.md`), alternatives are weighed, and ADRs are linked.
- [ ] Traceability table maps 100% of `REQ-xxx` to design sections.

## Tasks (`tasks.md`)
- [ ] Both `requirements.md` and `design.md` are `status: Approved`.
- [ ] Tasks (`T-001`, …) are small, ordered by dependency, and independently testable.
- [ ] Every task specifies linked `REQ-xxx`/`AC-xxx`, a test-first (Red) plan, files in scope, and a concrete DoD.
- [ ] 100% of `REQ-xxx`, `AC-xxx`, NFRs, and negative security/tenancy tests are covered.
- [ ] Zero out-of-spec tasks exist.
