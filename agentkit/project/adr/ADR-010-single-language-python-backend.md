---
id: ADR-010
title: Single-Language Python Backend (First Release M00–M05)
status: Proposed # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [Enterprise Architect, DDD Architect, Backend Engineer, Security Engineer, AI Engineer]
informed: [Product Owner, Frontend Engineer, QA Engineer]
---
# ADR-010: Single-Language Python Backend (First Release M00–M05)

## Context and Problem Statement

We evaluated whether **Java / Spring Boot** should serve the public HTTP APIs while **Python** handles the quantitative/ML and AI agent flows (a polyglot two-service split). However, in `options-copilot`, nearly all API endpoints are thin wrappers over Python engines: `QuantLib` / `py_vollib` pricing, `pgvector` similarity search, scenario and portfolio math, and the AI gateway with the 3-layer Compliance guardrail. We must decide whether to run a single-language Python backend or a polyglot Java + Python backend for the first release (`M00–M05`).

## Decision Drivers

- **Eliminate duplicate canonical models & contract drift:** Keep one canonical data model (`core/canonical/`) without maintaining parallel Java DTOs/entities and Python dataclasses.
- **Avoid unnecessary latency hops:** Every analytical or AI request would otherwise pay an extra Java → Python network serialization hop.
- **Single operational & security stack:** Avoid maintaining two CI pipelines, two dependency trees, two SAST/SCA configurations, and two runtime base images for a small team.
- **Single source of truth for tenancy & audit:** Enforce tenant resolution, PostgreSQL RLS, and `system.audit_log` writes in one place rather than coordinating across two backend languages.
- **Delivery speed without sacrificing production quality:** Ship the first release (`M00–M05`) faster while preserving a clean, contract-first extraction path if a JVM service is later justified ([ADR-005](ADR-005-production-grade-from-day-one.md)).

## Considered Options

1. **Option 1 (Chosen):** **Single Python 3.12 + FastAPI modular monolith** for the entire backend (`M00–M05`), with no Java services.
2. **Option 2:** **Polyglot backend** — Java 21 / Spring Boot 3.x API edge + Python compute/AI sidecar.

## Decision Outcome

**Chosen option:** **Option 1 — Single Python 3.12 + FastAPI modular monolith** for the first release (`M00–M05`), consistent with [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md) and [ADR-005](ADR-005-production-grade-from-day-one.md).

- **No Java services** in the first release (`M00–M05`).
- `standard-java.md` and `standard-spring-boot.md` remain **omitted** in [project.yaml](../project.yaml).

### Rationale
- Avoids defining the canonical data model twice, eliminating cross-language contract drift.
- Avoids an extra network hop and serialization overhead on every request.
- Avoids running two separate CI, security-scanning, and dependency stacks.
- Keeps tenancy resolution ([ADR-005](ADR-005-production-grade-from-day-one.md)) and immutable audit logging in a single codebase.
- Gets the first release out faster with a small team without compromising production-grade quality.

### Preserved Migration Path (Zero-Client-Change Extraction)
Even though the first release is single-language Python, three architectural boundaries keep a future extraction cheap and invisible to clients:
- **Versioned OpenAPI contracts** under `contracts/` (`CR-API-001`).
- **Ports and adapters** with the `bootstrap/` composition root and CI-enforced `import-linter` contracts ([layers-and-dependency-rules.md](../architecture/layers-and-dependency-rules.md)).
- **Outbox domain events** in `system.outbox_events` (`CR-OUTBOX-001`, `CR-EDA-001`).

Any endpoint group can therefore be extracted into a separate service without breaking Angular or external API clients.

### Revisit Triggers (Any ONE Starts a New Superseding ADR)
This decision **must** be revisited (by opening a new ADR that supersedes `ADR-010`) if **any single one** of the following triggers occurs:

1. **Transaction-heavy business domains:** We add billing/subscriptions beyond a hosted provider, complex organization administration, or full white-label management.
2. **Team composition:** The engineering team becomes mainly Java/Spring, or Java hires make up the majority of backend capacity.
3. **Measured API-edge scaling bottleneck:** A measured load test shows API-edge scaling needs distinct from compute — for example, **p95 latency on deterministic lookups breaches [nfrs.md](../architecture/nfrs.md) for 2 consecutive releases**, and root-cause analysis proves the bottleneck is in the API edge rather than the engines.
4. **Contractual / regulatory requirement:** An enterprise, white-label, or regulatory customer contractually requires a JVM- or Spring-based service.
5. **Independent release cadence:** A second product or channel (e.g., a partner API) requires an independent release cadence from the compute core.

#### Action If Triggered
Extract the **API edge** (auth, tenancy, entitlements, billing) as a **Spring Boot** service behind the **same versioned OpenAPI v1 contracts**. Keep Python compute as an internal service, enable `standard-java.md` and `standard-spring-boot.md` in `project.yaml`, and add automated consumer-driven contract tests between the Spring Boot edge and the Python compute service.

### Consequences

- **Good:** Single language, single canonical model, single CI/security/dependency toolchain, single tenancy/audit implementation, no extra network hop, faster first-release delivery.
- **Bad / Trade-off:** The engineering team needs **Python depth** (FastAPI, SQLAlchemy 2, typing/`mypy`, async/concurrency, `QuantLib`).
- **Bad / Trade-off:** API-edge features (auth, tenancy, entitlements) are built in FastAPI rather than Spring Security / Spring Boot.
- **Mitigation:** Enforce strict typing (`mypy --strict` on `core/`), `ruff`, `import-linter`, `SonarQube`, and contract tests in CI; keep edge boundaries clean behind OpenAPI v1 and `bootstrap/` so extraction remains straightforward if a revisit trigger fires.

### Confirmation

- `project.yaml` keeps `standard-java.md` and `standard-spring-boot.md` omitted and declares `Python 3.12` / `FastAPI` only.
- `import-linter` contracts 1–8 and `bootstrap/` composition root are enforced in CI (`M00a` / `M00e`).
- All public endpoints conform to `contracts/openapi-v1.yaml` (`CR-API-001`).

## Pros and Cons of the Options

### Option 1: Single Python 3.12 + FastAPI Modular Monolith
- **Good:** Zero cross-language duplication; lowest request latency (in-process calls to `QuantLib`/`py_vollib`/AI gateway); leanest CI and ops footprint; unified tenancy and audit logic.
- **Neutral:** Requires Python depth across API-edge and quant code.
- **Bad:** Less mature out-of-the-box enterprise ecosystem than Spring Boot if heavy transactional/ERP-like domains emerge (mitigated by explicit revisit triggers).

### Option 2: Polyglot Java/Spring Boot Edge + Python Compute Sidecar *(Rejected for First Release)*
- **Good:** Strong Spring Security/Boot ecosystem; familiar to JVM-heavy teams; independent scaling of edge vs. compute.
- **Neutral:** Still requires Python for `QuantLib`/`py_vollib`/data/AI.
- **Bad:** Duplicate canonical models and contract drift; extra network hop on nearly every endpoint; two CI/security/dependency stacks; split tenancy/audit coordination; slower first-release delivery.

## More Information

- Related ADRs: [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md), [ADR-005](ADR-005-production-grade-from-day-one.md), [ADR-006](ADR-006-identity-provider.md), [ADR-007](ADR-007-llm-provider-and-ai-gateway.md), [ADR-009](ADR-009-compliance-guardrail-design.md)
- Related baseline: [BASELINE.md](../BASELINE.md)
- Related config & architecture: [project.yaml](../project.yaml), [layers-and-dependency-rules.md](../architecture/layers-and-dependency-rules.md), [nfrs.md](../architecture/nfrs.md)
