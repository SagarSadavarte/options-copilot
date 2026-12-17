---
id: ADR-005
title: Production-Grade from Day One (No Throwaway MVP Stack)
status: Accepted # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [Enterprise Architect, DDD Architect, Security Engineer, Backend Engineer, Frontend Engineer, Data Engineer]
informed: [Product Owner, QA Engineer]
---
# ADR-005: Production-Grade from Day One (No Throwaway MVP Stack)

## Context and Problem Statement

`options-copilot` operates in a regulated-adjacent financial analytics domain handling user-uploaded portfolios/journals, third-party licensed market data, AI-generated explanations, and compliance guardrails. Building a throwaway "MVP prototype" stack and planning to rewrite tenancy, authentication, eventing, IaC, audit logging, and CI quality gates later creates high rewrite cost, security exposure, and regulatory risk. We must establish the binding engineering posture for `stage: production` in `project.yaml`: **"MVP" means first-release scope (`M00–M05`) only — never reduced engineering quality.**

## Decision Drivers

- **Zero architectural rewrites:** Structural choices (module boundaries, canonical schema, tenancy, IdP/RBAC, outbox, IaC, observability, audit logging) are cheap to build correctly on day one and expensive/risky to retrofit.
- **Regulatory & compliance readiness:** Immutable audit trails of AI outputs and compliance decisions, tenant isolation (RLS), and secrets management are required before onboarding the first external user.
- **B2C-to-B2B/white-label path via configuration:** Retail users, teams, and white-label partners must share the same organization-based tenant model without a schema migration.
- **Strict discipline on capacity vs. architecture:** Keep operational cost lean at launch by deferring **only** pure capacity/scaling levers, not architectural correctness.
- **Agent guardrail:** Prevent coding agents from rationalizing shortcuts as "just for MVP."

## Considered Options

1. **Option 1 (Chosen):** **Production-grade from day one** (`stage: production`). Build all structural "decide-now" foundations in `M00` and enforce them in CI; defer **only** pure capacity/scale-later items.
2. **Option 2:** Throwaway MVP stack (`stage: mvp`) with single-user auth, personal-only tenancy, no outbox/events, manual infra, and no SonarQube/contract tests, planning a rewrite after the 90-day 50–100 user test.
3. **Option 3:** Full enterprise distributed microservices on day one (AKS, Kafka cluster, multi-region active-active, TimescaleDB, separate vector DB).

## Decision Outcome

**Chosen option:** **Option 1 — Production-grade from day one** inside a clean modular monolith (`stage: production`).

### 1. Definition of "MVP" & Non-Negotiable Agent Rule

- **"MVP" = first-release scope (`M00–M05`) only.** It defines *which features* ship first, **never** lower code quality, weaker security, missing tests, or skipped governance.
- **Mandatory agent rule:** **Agents must never introduce "temporary MVP shortcuts"** (e.g., hardcoded auth bypasses, SQLite in place of PostgreSQL, skipping RLS/tenant scoping, skipping contract tests, skipping outbox writes, skipping audit logging, inline secrets, `TODO: fix in prod`, or bypassing `import-linter` / SonarQube gates). If a task seems blocked by a missing foundation, stop and raise it rather than shipping a shortcut.
- *(Note on earlier ADR wording: Accepted [ADR-001](ADR-001-market-agnostic-core.md) remains valid and immutable; its references to "MVP" and "modular monolith" are interpreted strictly under this definition.)*

### 2. Decide-Now Items (Built from Day One)

| Area | Requirement |
|---|---|
| **Modular monolith with enforced boundaries** | Python 3.12 + FastAPI organized by bounded context / domain module; boundaries enforced automatically in CI via `import-linter` (core never imports adapters, vendor SDKs, FastAPI, or `legacy/`). |
| **Canonical data model** | Single internal schema for underlyings, option contracts, chain snapshots, corporate actions, corporate events, and dividends ([ADR-001](ADR-001-market-agnostic-core.md)). |
| **Organization-based tenancy & tenant-resolution rule** | `CR-TENANT-001` and `CR-RAG-001` enabled from day one. Every tenant is an organization; each retail user receives an **auto-created single-member organization** at signup. Teams and white-label deployments are configuration, not a redesign. **Authoritative tenant-resolution rule:** IdP **token claims are authoritative** for the user's authorized organization(s) and roles; `X-Tenant-Id` selects **only** among the organizations present in the token claims (never grants access). Any mismatch (requesting an org not in token claims) returns **`403 Forbidden` + immutable security/audit log entry**. **PostgreSQL RLS** is enforced as **defense-in-depth** (second layer, never the sole check). |
| **Real IdP + RBAC / entitlements** | **Microsoft Entra External ID** ([ADR-006](ADR-006-identity-provider.md), OIDC/OAuth2) with role-based access control and feature entitlements enforced on the backend and reflected in the Angular Dashboard Shell (`ui-shell.json`). No hand-rolled password auth. |
| **Versioned OpenAPI + contract tests** | `CR-API-001` enforced; versioned OpenAPI specs in `contracts/` validated in CI via automated contract tests (`schemathesis` and/or `pact-python`) plus schema checks on event envelopes. |
| **Transactional outbox in PostgreSQL** | `CR-OUTBOX-001` and `CR-EDA-001` enabled from day one. Domain state changes and versioned event envelopes are committed atomically in the same PostgreSQL transaction and relayed via `SKIP LOCKED` polling. |
| **Terraform IaC** | All cloud infrastructure (PostgreSQL 16, Redis, secrets vault, networking, Azure Container Apps, IdP integration) defined and provisioned via Terraform under `infra/` — no click-ops production resources. |
| **Audit log of AI outputs & compliance decisions** | Immutable, append-only audit log recording every AI-generated output and every Compliance guardrail verdict (model ID, model version, prompt version, deterministic input reference, output/rewrite, verdict, market `profile_version`, org/tenant ID, timestamp) per `CR-AI-001` and [ADR-007](ADR-007-llm-provider-and-ai-gateway.md). |
| **Secrets vault** | All runtime secrets (DB credentials, Redis auth, IdP client secrets, vendor API keys, LLM API keys) stored in a dedicated secrets vault (e.g., Azure Key Vault) and injected at runtime (`CR-SEC-002`). |
| **CI quality, security & contract gates** | **SonarQube** quality gate (`pytest-cov` + Angular lcov), static typing (`mypy`), lint/format (`ruff`), boundary checks (`import-linter`), security scans (SAST/dependency/secret scan), contract tests, and `agentkit validate` + `validate_markets.py` run on every PR. |
| **Market profile versioning, `regulatory_mode` & go-live gate** | Every market profile YAML carries a semver `profile_version` (recorded in the Compliance audit log), `effective_date`, `regulatory_mode` (`education_only` default \| `licensed_ra_ia`), and a separate `go_live` boolean alongside `enabled`. Market delay policies (e.g., `in.yaml` minimum 30-day lag) apply when `regulatory_mode` is `education_only` (`applies_when_regulatory_mode`). The validator blocks `go_live: true` if any `TODO-legal` marker remains in `compliance_profile` or `legal_review_status != approved`. |

### 3. Scale-Later Items (Pure Capacity / Operational Levers Only)

These are the **only** items deferred past day one. Each is a configuration or infrastructure-capacity change, **not** an architectural redesign:

1. **Replica counts** (horizontal autoscaling rules for API / workers)
2. **Kubernetes / AKS** (graduating from Azure Container Apps to AKS when workload density or orchestration control requires it)
3. **Kafka broker** (enabling `standard-kafka.md` and pointing the outbox relay to Kafka when event throughput or external fan-out requires it)
4. **Multi-region deployment** (active-passive or active-active failover across regions)
5. **Read replicas** (PostgreSQL read scaling for heavy analytical/similarity queries)
6. **TimescaleDB** (hypertable compression/partitioning if historical option chain volume outgrows standard PostgreSQL 16 partitioned tables)

### Consequences

- **Good:** Eliminates the post-MVP rewrite cliff; retail, team, and white-label customers run on one architecture from day one.
- **Good:** Security, tenant isolation, compliance auditability, and CI quality gates are verifiable before onboarding the first user.
- **Good:** Keeps launch cloud spend low by running a modular monolith on Azure Container Apps + single Postgres 16 + Redis (no idle AKS/Kafka/multi-region bills).
- **Bad / Trade-off:** Slightly higher upfront effort in `M00-platform` (Terraform, IdP wiring, outbox table/relay, audit log, SonarQube/OTel setup) before `M01` user-facing features ship.
- **Mitigation:** Keep `M00-platform` strictly scoped to the shared core and production plumbing; deliver `M00` in small, atomic, TDD-verified tasks (`T-xxx`).

### Confirmation

- `project.yaml` has `stage: production` and `rules.not_applicable: []` (`CR-OUTBOX-001`, `CR-EDA-001`, `CR-TENANT-001`, `CR-RAG-001` all enabled).
- `M00-platform` `requirements.md` and `design.md` cover every decide-now item above (no shortcuts).
- CI enforces SonarQube, security scans, contract tests, `import-linter`, `mypy`, `ruff`, `pytest`, and AgentKit/market validation.
- **Cross-tenant acceptance tests (mandatory in `M00` and every module handling tenant data):** Prove that a user in Tenant A cannot read, mutate, query `pgvector` embeddings for, or access audit logs of Tenant B — including tests that spoof `X-Tenant-Id: <tenant-B>` with a valid Tenant A token (asserting **`403 Forbidden`** and an **audit log entry**), plus direct DB/RLS tests verifying row isolation even if an application query omits a `WHERE tenant_id = ...` filter.
- Code reviews explicitly reject any PR introducing "temporary MVP shortcuts."

## Pros and Cons of the Options

### Option 1: Production-Grade from Day One (Modular Monolith)
- **Good:** Best balance of architectural rigor, compliance readiness, and lean launch cost; clear scale-later capacity levers.
- **Neutral:** Requires discipline in `M00-platform` specification and review.
- **Bad:** Higher initial setup effort than a quick script/prototype.

### Option 2: Throwaway MVP Stack
- **Good:** Marginally faster initial demo.
- **Neutral:** None.
- **Bad:** Guaranteed rewrite of tenancy, auth, outbox, IaC, and audit logging; unacceptable security/compliance risk for external financial-analytics users.

### Option 3: Full Distributed Microservices on Day One
- **Good:** Theoretical maximum independent scaling.
- **Neutral:** Clear network boundaries.
- **Bad:** High fixed operational cost (AKS, Kafka, multi-region) and slow iteration velocity before reaching 50–100 active users.

## More Information

- Related ADRs: [ADR-001](ADR-001-market-agnostic-core.md), [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md), [ADR-006](ADR-006-identity-provider.md), [ADR-007](ADR-007-llm-provider-and-ai-gateway.md)
- Related baseline: [BASELINE.md](../BASELINE.md)
- Related config: [project.yaml](../project.yaml), [ui-shell.json](../config/ui-shell.json)
- Related core rules: `CR-OUTBOX-001` ([rule-outbox-pattern.md](../../core/rules/rule-outbox-pattern.md)), `CR-EDA-001` ([rule-event-driven-design.md](../../core/rules/rule-event-driven-design.md)), `CR-TENANT-001` ([rule-multi-tenancy.md](../../core/rules/rule-multi-tenancy.md)), `CR-AI-001` ([rule-ai-boundaries.md](../../core/rules/rule-ai-boundaries.md))
