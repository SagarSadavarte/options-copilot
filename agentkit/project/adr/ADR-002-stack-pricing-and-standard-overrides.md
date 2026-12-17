---
id: ADR-002
title: Production Stack, American Pricing Library, and Core Standard Overrides
status: Accepted # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [DDD Architect, Backend Engineer, Frontend Engineer, Data Engineer, QA Engineer]
informed: [Product Owner, Security Engineer]
---
# ADR-002: Production Stack, American Pricing Library, and Core Standard Overrides

## Context and Problem Statement

`options-copilot` is built **production-grade from day one** (`stage: production`; see [ADR-005](ADR-005-production-grade-from-day-one.md) — "MVP" means first-release scope `M00–M05` only, not reduced quality). We need a confirmed production technology stack, an American-style options pricing and implied volatility (IV) engine, and explicit project-level overrides where AgentKit's core standards assume Java/Spring tooling. Because `py_vollib` implements **Black-Scholes (European) only** while US equity options are **American-style**, relying solely on `py_vollib` would misprice US equity options and distort Greeks/IV (especially around discrete dividends and deep in-the-money puts). At the same time, we must support fast bulk historical IV/Greeks computation for the Historical Similarity Engine (`M01`) and honor AgentKit's rule to record standard overrides rather than silently ignoring them.

## Decision Drivers

- **Pricing correctness for American equity options:** Accurate pricing, Greeks, and IV for US equity/ETF options including early exercise and discrete dividends.
- **Bulk historical throughput:** Ability to compute EOD/snapshot IV and Greeks across millions of historical option contract-days during `M01` backfill without prohibitive runtime or infrastructure cost.
- **MVP velocity & prototype reuse:** Reuse the Python quantitative ecosystem (`pandas`, `numpy`, `py_vollib` for European) already used in `legacy/copi.py`.
- **Production-grade operational simplicity:** Keep relational data, vector similarity embeddings (`pgvector`), and the transactional outbox together in PostgreSQL 16 (paired with Redis for caching/rate limiting), avoiding premature distributed infrastructure while allowing pure capacity scale-out (Kafka broker, AKS, read replicas, TimescaleDB, multi-region) without redesign.
- **Dashboard Shell compatibility:** Reuse the AgentKit Angular Dashboard Shell pack (`ui-shell.json` enabled).
- **Auditability of standard overrides:** Map every Java/Spring assumption in enabled core standards to its concrete Python/FastAPI equivalent.

## Considered Options

### A. Application Stack
1. **Option A1 (Chosen):** **Python 3.12 + FastAPI modular monolith** (enforced boundaries via `import-linter`); **PostgreSQL 16 + `pgvector`** (with transactional outbox); **Redis**; **Microsoft Entra External ID** ([ADR-006](ADR-006-identity-provider.md)); **LLM provider port / AI gateway with Azure OpenAI default candidate** ([ADR-007](ADR-007-llm-provider-and-ai-gateway.md)); **Angular** (AgentKit Dashboard Shell); **Terraform** IaC deploying to **Azure Container Apps** (with **AKS** scale-later path); **OpenTelemetry**; **SonarQube**; `uv` + `npm` tooling.
2. **Option A2:** Java 21 / Spring Boot 3.x backend + Angular + PostgreSQL (with a separate Python sidecar for quant math).

### B. American Pricing & IV Implementation
1. **Option B1 (Chosen):** **`QuantLib-Python` (`QuantLib`)** as the **reference/primary** American pricing & IV engine (with `FdBlackScholesVanillaEngine` / finite-difference or Cox-Ross-Rubinstein / Trigeorgis binomial engines supporting discrete dividends), paired with **`py_vollib`** (or vectorized Black-Scholes / `QuantLib`) for European options. Allow an optional **Numba/NumPy-vectorized Bjerksund-Stensland (2002)** fast path *only if* backfill profiling proves `QuantLib` is a bottleneck, validated continuously against `QuantLib` in tests.
2. **Option B2:** **In-house tested binomial (CRR) / Bjerksund-Stensland (2002)** implementation in pure Python/NumPy (no `QuantLib` dependency), with `QuantLib` or published textbook examples as test oracle only.

## Decision Outcome

**Chosen options:** **Option A1** (Python 3.12 + FastAPI modular monolith, PostgreSQL 16 + `pgvector`, Redis, Microsoft Entra External ID, Azure OpenAI via AI gateway, Angular Dashboard Shell, Terraform, ACA → AKS, OpenTelemetry, SonarQube) and **Option B1** (**`QuantLib-Python`** for American pricing/IV, discrete dividends supported natively; `py_vollib` for European Black-Scholes; optional vectorized Bjerksund-Stensland fast path gated by profiling and cross-checked against `QuantLib`).

### 1. Production Stack Summary
- **Backend & Quant Services:** **Python 3.12 + FastAPI modular monolith** with strict module boundaries enforced by `import-linter`, Pydantic v2, SQLAlchemy 2.x + Alembic, `pandas`, `numpy`, `py_vollib` (European), `QuantLib` (American). *(Note: local dev environment must provision Python 3.12 via `uv` or installer; see `project.yaml`.)*
- **Database & Similarity Store:** **PostgreSQL 16 + `pgvector`** (relational metadata, canonical snapshots, versioned feature vectors, audit logs, and transactional outbox table; HNSW/IVFFlat indexing decided in `M01` `design.md`).
- **Cache & Ephemeral State:** **Redis** (hot chain snapshot caching, rate limiting, and idempotency/session support as needed; tenant-scoped keys per `CR-TENANT-001`).
- **Identity Provider (IdP) & Access Control:** **Microsoft Entra External ID** (OIDC/OAuth2 JWTs with authoritative org/tenant claims, RBAC roles, and entitlements; Keycloak rejected due to self-hosting ops — see [ADR-006](ADR-006-identity-provider.md)).
- **LLM & AI Gateway:** Provider-agnostic `LLMProvider` port behind an internal AI gateway, with **Azure OpenAI** as the default candidate, no-training/data-retention controls, and prompt/model versioning feeding the audit log (see [ADR-007](ADR-007-llm-provider-and-ai-gateway.md)).
- **Frontend:** **Angular** (using AgentKit Dashboard Shell pack; `agentkit/project/config/ui-shell.json` enabled, `multiTenant: true`).
- **Messaging & Events:** **PostgreSQL transactional outbox** from day one (`CR-OUTBOX-001` and `CR-EDA-001` enabled). Domain events are written atomically in the same local Postgres transaction using standard versioned envelopes and relayed by a polling publisher (`SKIP LOCKED`). Introducing a **Kafka broker** is a scale-later configuration switch, not a redesign.
- **Infrastructure & Deployment:** **Terraform IaC** provisioning **Azure Container Apps (ACA)** as the initial production runtime, with a clean scale-later migration path to **Azure Kubernetes Service (AKS)** when workload density/control demands it. Secrets are stored in a **secrets vault** (e.g., Azure Key Vault).
- **Observability:** **OpenTelemetry** (traces, metrics, structured logs with correlation/causation IDs and tenant context, exported via OTLP; see `standard-observability.md`).
- **Quality Gate:** **SonarQube** in CI (coverage from `pytest-cov`, lint/security hotspots, quality gate enforced on PRs; see `standard-sonarqube.md`).
- **Multi-tenancy:** **Organization-based tenants from day one** (`CR-TENANT-001` and `CR-RAG-001` enabled, enforced via Postgres RLS). Each retail user gets an auto-created single-member organization; teams and white-label are configuration.

### 2. Dividend Handling & American Pricing Details
- **Discrete dividends (preferred for single-stock US/CA equity options):** Pass known ex-dividend dates and cash dividend amounts from the canonical `Dividends` dataset (up to expiry, strictly point-in-time as known on `as_of`) into `QuantLib`'s `FdBlackScholesVanillaEngine` with `DividendSchedule` (escrowed dividend model) or discrete-dividend binomial tree. *(Note: Bjerksund-Stensland 2002 natively uses continuous dividend yield only; approximating discrete dividends via PV-subtracted spot is less accurate near ex-div dates and must be explicitly bounded.)*
- **Continuous dividend yield (default for indices/ETFs or fallback):** Use `FlatForward` dividend yield term structure from the market profile/underlying when discrete dividend schedules are absent or configured for index/ETF options (`dividend_handling` field in market profile YAML).
- **Performance for bulk historical IV/Greeks:**
  - `QuantLib-Python` calls into C++ via SWIG, avoiding pure-Python loops for tree/PDE solves, but carries per-call Python/SWIG object-creation overhead (~tens to hundreds of microseconds per option depending on grid/steps).
  - Mitigation for `M01` backfill: (a) batch via `multiprocessing` across CPU cores, (b) reuse `QuantLib` term structures/schedules per `(underlying, as_of_date)` instead of reconstructing per contract, (c) cache computed IV/Greeks immutably keyed by `(contract_id, as_of_date, model_version, market_data_hash)`, and (d) solve IV only on valid quotes (bid/ask > 0 or price above intrinsic-value floor; mark invalid quotes as `null`/invalid rather than filling).
  - If profiling shows backfill throughput is insufficient, add a vectorized Bjerksund-Stensland (2002) fast path behind the same internal `PricingEngine` interface and gate it against `QuantLib` tolerances.
- **No-arbitrage / IV failure handling:** Never forward-fill or backward-fill failed/zero IVs across contracts or dates (fixes `legacy/copi.py` bug). Mark as `iv_status = INVALID` with reason code.

### 3. Known-Answer Tests & Tolerances (Mandatory)
Every pricing engine implementation must pass deterministic known-answer tests against reference values (`QuantLib` high-resolution reference or published textbook examples such as Haug, *The Complete Guide to Option Pricing Formulas*, and Hull):
- **European Black-Scholes (`py_vollib` vs. `QuantLib` `AnalyticEuropeanEngine` / Haug):**
  - Price: `<= 1e-6` absolute (or `1e-4` relative for deep ITM)
  - Delta: `<= 1e-6`
  - Gamma: `<= 1e-6`
  - Vega (per 1% vol): `<= 1e-5`
  - Theta (per calendar day): `<= 1e-5`
  - IV round-trip (`iv(price(sigma)) - sigma`): `<= 1e-5` (0.001 vol points) for non-degenerate options (away from zero vega / deep-ITM/OTM floor)
- **American Options (`QuantLib` FD/binomial vs. published Haug/Hull examples & high-grid reference):**
  - Price: `<= 1e-3` absolute (or `1e-3` relative) for standard strikes/tenors
  - Delta: `<= 1e-3`
  - Gamma: `<= 2e-3`
  - Vega / Theta: `<= 2e-3` relative (finite-difference bump consistency)
  - IV round-trip: `<= 1e-4` (0.01 vol points)
  - *Property tests (`hypothesis`):* Put-call parity bounds (American: `S - D - K <= C - P <= S - K*e^(-rT)`), monotonicity in strike and expiry, convexity in strike (butterfly >= 0), and `American >= European` for identical inputs.

*(Exact tolerances may be tightened in `M00-platform` `design.md`.)*

### 4. Project Overrides for Core Standards (Java/Spring → Python/FastAPI)
Per `AGENTS.md` §2 and `project.yaml`, the following Java/Spring-specific items in enabled core standards are overridden with Python equivalents rather than silently ignored:

| Core Standard | Original Item (Java/Spring) | Project Override (Python / FastAPI) |
|---|---|---|
| `standard-testing.md` (front-matter) | `applies_to: ["**/src/test/**", ...]` | `backend/tests/**` (and `frontend/**/*.spec.ts` for Angular) |
| `standard-testing.md` (Rule 3) | `should_<expected>_when_<condition>` (Java) | `test_should_<expected>_when_<condition>` (`pytest` naming convention) |
| `standard-testing.md` (Rule 6) | Pact or Spring Cloud Contract | Versioned OpenAPI contract tests via `schemathesis` and/or `pact-python` from day one (no Spring Cloud Contract); AsyncAPI/JSON Schema validation for outbox event envelopes |
| `standard-testing.md` (Rule 10) | PIT (Java) / Stryker (TS) mutation testing | `mutmut` (Python, targeted on pricing/compliance domain modules) / Stryker (TS) |
| `standard-testing.md` (Rule 12) | `Awaitility` for async work | `pytest-asyncio` + deterministic fake clock / bounded `asyncio.wait_for` (no `time.sleep`) |
| `standard-testing.md` (Tooling) | JUnit 5, AssertJ, Mockito | `pytest`, standard `assert` (with `pytest.approx`), `unittest.mock` / fakes, **`hypothesis`** (property-based tests) |
| `standard-testing.md` (Tooling) | Testcontainers (Java) | `testcontainers` (`testcontainers-python`) with `pgvector/pgvector:pg16` for Postgres integration tests (never SQLite as a Postgres substitute) |
| `standard-testing.md` (Tooling) | ArchUnit | **`import-linter`** (enforcing that shared core never imports adapters, vendor SDKs, FastAPI, or `legacy/`) + architecture fitness test for synthetic market `xx` |
| `standard-testing.md` (Tooling) | JaCoCo / SonarQube gate | `pytest-cov` (Cobertura/XML coverage report fed into **SonarQube** gate) + **`ruff`** (lint/format) + **`mypy`** (strict static typing on core domain) |
| `standard-observability.md` | Micrometer / Spring Boot Actuator examples | **OpenTelemetry** Python SDK + `opentelemetry-instrumentation-fastapi` / `sqlalchemy` / `redis` + OTLP exporter + FastAPI `/health/live` & `/health/ready` |
| `standard-sonarqube.md` | JaCoCo / Maven Sonar scanner | `sonar-scanner` CLI (or GitHub Action) consuming `pytest-cov` XML and Angular lcov reports; quality gate enforced in CI |
| `standard-documentation.md` (front-matter) | `applies_to: [..., "**/*.java", ...]` | `**/*.py` (alongside `**/*.md`, `**/*.ts`) |
| `standard-documentation.md` (Rule 2) | `docs/adr/NNNN-title.md` | `agentkit/project/adr/ADR-XXX-title.md` (per AgentKit v1.4.0 layout and template) |
| `standard-documentation.md` (Rule 6) | Javadoc / TSDoc | Google- or NumPy-style Python docstrings (with type annotations checked by `mypy`) documenting non-obvious contracts, units (e.g., annualized vol, decimal rates, calendar vs. trading days), nullability, and exceptions |
| `standard-documentation.md` (Rule 7) | `TODO(ABC-123)` only | Allow `TODO-legal` (counsel review pending) and `TODO-verify` (external market/vendor fact pending verification) in config/ADR/spec docs, in addition to `TODO(ABC-123)` in code |
| `standard-security.md`, `standard-api-security.md`, `standard-database-security.md` | Java code examples | Semantic security rules remain **fully binding**; implement using FastAPI dependencies, Pydantic validation, SQLAlchemy parameterized queries, and Postgres RLS/tenant scoping |

### Consequences

- **Good:** Single backend language (Python) for both API and quant math — eliminates Java↔Python IPC overhead, dual deployments, and serialization bugs during MVP.
- **Good:** `QuantLib-Python` provides battle-tested C++ numerical solvers for American options and discrete dividends, avoiding subtle edge-case bugs in hand-rolled PDEs/trees.
- **Good:** Standard overrides are explicit, auditable, and directly enforceable via `pytest`, `hypothesis`, `mypy`, `ruff`, and `import-linter`.
- **Bad / Trade-off:** `QuantLib-Python` is a large compiled dependency (wheel size, SWIG API ergonomics) and is slower per-contract than a raw vectorized Cython/Numba Bjerksund-Stensland loop.
- **Bad / Trade-off:** `uv` and Python 3.12 must be available on developer machines and CI (note: Windows dev machine currently has Python 3.11 and 3.14 on `PATH`).
- **Mitigation:** Wrap `QuantLib` and `py_vollib` behind a narrow internal `PricingEngine` port (`CR-DDD-001` / `standard-testing.md` Rule 13) so the underlying solver can be swapped or augmented with a vectorized fast path without changing callers. Install Python 3.12 via `uv python install 3.12` (or official installer) before `M00` implementation.

### Confirmation

- `M00-platform` `design.md` specifies exact `PricingEngine` interface, `QuantLib` grid/step parameters, and `pyproject.toml` dependency pins (`CR-DEP-001`).
- CI runs `pytest` (including known-answer tests and `hypothesis` property tests), `mypy`, `ruff`, and `import-linter`.
- `M00` benchmarks bulk IV/Greeks throughput on a realistic sample (e.g., 50,000 option rows) and records whether `QuantLib` alone meets backfill SLA or if the Bjerksund-Stensland fast path is needed.

## Pros and Cons of the Options

### Option B1: `QuantLib-Python` (with optional vectorized BS-2002 fast path)
- **Good:** Industry-standard accuracy; native discrete dividend support (`DividendSchedule`); handles both European and American; eliminates risk of writing buggy numerical code; prebuilt wheels available for Linux/Windows/macOS on PyPI (`QuantLib`).
- **Neutral:** Wrapper needed to translate SWIG objects to/from canonical Python dataclasses and handle error codes cleanly.
- **Bad:** Higher per-call overhead than vectorized NumPy/Numba; C++ binary dependency; less Pythonic API.

### Option B2: In-house Binomial (CRR) / Bjerksund-Stensland (2002)
- **Good:** Tiny dependency footprint; easy to vectorize in NumPy/Numba for very fast bulk backfills; full control over code.
- **Neutral:** Still needs `QuantLib` or published datasets as a validation oracle.
- **Bad:** High implementation/maintenance risk for discrete-dividend adjustments (escrowed vs. spot-adjusted), Greeks stability (especially gamma/theta near expiry and deep ITM), IV root-finding edge cases (Brent/Newton convergence), and odd-even oscillation in CRR trees.

## More Information

- Related ADR: [ADR-001](ADR-001-market-agnostic-core.md), [ADR-005](ADR-005-production-grade-from-day-one.md), [ADR-006](ADR-006-identity-provider.md), [ADR-007](ADR-007-llm-provider-and-ai-gateway.md), [ADR-010](ADR-010-single-language-python-backend.md)
- Related baseline: [BASELINE.md](../BASELINE.md)
- Related standards: [standard-testing.md](../../core/standards/standard-testing.md), [standard-documentation.md](../../core/standards/standard-documentation.md)
- Related config: [project.yaml](../project.yaml)
