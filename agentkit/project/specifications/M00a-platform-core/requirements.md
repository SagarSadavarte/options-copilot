---
status: In Review # Draft | In Review | Approved (Human only)
module: M00a-platform-core
owner: Sagar Sadavarte
version: 0.2.1
approved_by: ""
approved_at: ""
---
# Requirements: `M00a-platform-core`

> **Governance note:** Scoped strictly to `M00a-platform-core` in [module-map.md](../../architecture/module-map.md) (v0.2). First of five sequential platform spec units (`M00a → M00b → M00c → M00d → M00e`). Status is **`Draft`** for review; no `design.md`, `tasks.md`, or production code may be started until approved (`CR-SDD-001`).

## 1. Problem

Before any product capability (`M01–M05`) or downstream platform unit (`M00b–M00e`) can be built, `options-copilot` needs a verified, production-grade foundational skeleton that enforces hexagonal dependency boundaries, isolates external market data formats behind a canonical model and adapter port, persists immutable point-in-time market history without look-ahead overwrites, guarantees atomic event publishing via a PostgreSQL transactional outbox (`CR-OUTBOX-001`), and records immutable audit entries (`system.audit_log`). Without `M00a`, subsequent modules would risk coupling directly to vendor SDKs or persistence internals, leaking market-specific conditionals into the core, or introducing "temporary MVP shortcuts" prohibited by [ADR-005](../../adr/ADR-005-production-grade-from-day-one.md).

## 2. Goals

- **G-01 — Enforced hexagonal skeleton:** Establish the backend Python 3.12 package layout (`bootstrap/`, `core/`, `engines/`, `compliance/`, `ai/`, `adapters/`, `application/`, `api/`) with all 10 architecture boundary contracts (including `import-linter` contracts 1–8, AST literal check #9, and synthetic market `xx` fitness test #10) passing on the empty skeleton.
- **G-02 — Declarative market governance:** Load and validate `agentkit/project/config/markets/*.yaml` at startup and enforce `enabled`, `go_live`, and `regulatory_mode` gates without core code edits.
- **G-03 — Point-in-time canonical data store:** Deliver the canonical domain models, `MarketDataAdapter` port (`us` split-vendor facade + `ca`/`india` stubs), and `shared.*` PostgreSQL 16 schema with `known_at_ts_utc` on every point-in-time (PIT) table, **all PIT tables append-only** with grant-enforced `UPDATE`/`DELETE` denial, lifecycle-only updates on `underlyings`/`option_contracts`, and automated 3-month-ahead partition maintenance.
- **G-04 — Reliable eventing & immutable audit foundation:** Deliver `system.outbox_events` (client-generated UUIDs, no `RETURNING`, atomic same-transaction writes, at-least-once `SKIP LOCKED` relay with `event_id` idempotency, retry/backoff, and dead-lettering) and `system.audit_log` (client-generated UUIDs, no `RETURNING`, append-only, `INSERT`-only grant-enforced, 3-month-ahead partitions).
- **G-05 — Core operational surface:** Deliver Redis cache/rate-limiter adapters behind ports (no-sleep `PTTL` + injected `Clock` tests), OpenTelemetry instrumentation, and `GET /health/live`, `GET /health/ready`, `GET /api/v1/markets`, and `GET /api/v1/markets/{code}` backed by a versioned OpenAPI v1 contract (`CR-API-001`).

## 3. Non-Goals (Out of Scope)

- **NG-01 — Authentication, identity, tenancy & RBAC (`M00b-identity-tenancy`):** No Microsoft Entra External ID JWT verification, `X-Tenant-Id` middleware, `tenant.*` schema/tables, RLS policies, pre-tenant `user_sub` policy, or entitlements. *(Note: `M00a` creates only the base `NOBYPASSRLS` DB roles needed to enforce `shared.*`/`system.*` grant tests; `M00b` attaches `tenant.*` grants and RLS.)*
- **NG-02 — Pricing, Greeks & IV engine (`M00c-pricing`):** No `PricingEngine` implementation, `py_vollib`, `QuantLib`, dividend pricing math, IV solver, or `/api/v1/markets/{code}/chains` endpoint.
- **NG-03 — AI gateway & Compliance guardrail (`M00d-ai-compliance`):** No `LLMProvider` adapter, Azure OpenAI client, `{slot}` template filler, regex/LLM-judge Compliance agent, or agent orchestration logic.
- **NG-04 — Infrastructure IaC, full CI & Angular shell (`M00e-infra-ci-shell`):** No Terraform modules, SonarQube/full CI pipeline wiring, or Angular Dashboard Shell UI scaffolding. *(Note: `M00a` includes a **minimal** GitHub Actions workflow `.github/workflows/backend-ci.yml` running `lint-imports`, `ruff`, `mypy`, and `pytest` with `testcontainers`; full CI, SonarQube, and security/deployment pipelines stay in `M00e`.)*
- **NG-05 — Production US vendor data ingestion:** No live/production calls to Massive, ORATS, Databento, or Cboe DataShop until [ADR-008](../../adr/ADR-008-us-vendor-contract.md) is `Accepted`. `UsMarketDataAdapter` runs against recorded fixture / in-memory sub-clients in `M00a`.
- **NG-06 — Product modules (`M01–M05`):** No similarity search, `pgvector` feature store, contract liquidity scoring, strategy comparison, portfolio upload, or chat.

## 4. Users & Personas

| Actor / Role | Description | Key Permissions / Constraints |
|---|---|---|
| **Platform / Backend Engineer** | Implements `M00a–M05` modules using the skeleton, ports, and `import-linter` contracts | Must pass all 10 boundary contracts; cannot import `adapters/` outside `bootstrap/` or import `legacy/`. |
| **Container Runtime / Orchestrator (ACA)** | Probes `/health/live` and `/health/ready` | Read-only access to health endpoints; no sensitive stack traces or secrets exposed. |
| **API Client (e.g., Angular Shell)** | Queries `GET /api/v1/markets` for available markets | Receives only enabled (and in `prod`, `go_live: true`) markets with non-sensitive metadata. *(Auth enforcement added in `M00b`.)* |
| **DB Role `app_api`** | Backend API runtime DB role (`NOBYPASSRLS`) | `SELECT` only on `shared.*`; `INSERT` only (no `SELECT`/`UPDATE`/`DELETE`) on `system.audit_log` and `system.outbox_events`. |
| **DB Role `app_worker`** | Background worker / ingestion DB role (`NOBYPASSRLS`) | `SELECT/INSERT` on all 5 PIT tables (no `UPDATE`/`DELETE`); `SELECT/INSERT` + lifecycle-column-only `UPDATE` on `shared.underlyings` and `shared.option_contracts`; `INSERT` only (no `SELECT`/`UPDATE`/`DELETE`) on `system.audit_log` and `system.outbox_events`. |
| **DB Role `app_relay`** | Outbox relay worker DB role (`NOBYPASSRLS`) | No access to `shared.*`; `SELECT/UPDATE` (`SKIP LOCKED`) on `system.outbox_events`; `INSERT` only on `system.audit_log`. |

## 5. Requirements (`REQ-xxx` — EARS Style)

> EARS keywords: **Ubiquitous** (`THE system SHALL…`), **Event-driven** (`WHEN <trigger>, THE system SHALL…`), **State-driven** (`WHILE <state>, THE system SHALL…`), **Unwanted behavior** (`IF <condition>, THEN THE system SHALL…`), **Optional** (`WHERE <feature>, THE system SHALL…`).

| ID | Type | EARS Requirement | Priority | Reference |
|---|---|---|---|---|
| `REQ-001` | Ubiquitous | **THE** repository **SHALL** provide the Python 3.12 backend package skeleton under `backend/src/options_copilot/` containing `bootstrap/`, `core/` (`canonical/`, `ports/`, `config/`, `pricing/`), `engines/`, `compliance/`, `ai/`, `adapters/` (`markets/us/`, `markets/ca/`, `markets/india/`, `persistence/`, `cache/`), `application/`, and `api/`, with `adapters/markets/india/` used for India (`market_code` `"in"`). | Must | [layers-and-dependency-rules.md](../../architecture/layers-and-dependency-rules.md) |
| `REQ-002` | Event-driven | **WHEN** `import-linter` and the architecture test suite run against the `M00a` package skeleton, **THE** checks **SHALL** verify and pass all 10 boundary contracts from `layers-and-dependency-rules.md` (contracts 1–8 `import-linter` rules including `bootstrap/` as the sole importer of `adapters/` and zero imports from `legacy/`, contract 9 AST check forbidding market-code literals in `core/`/`engines/`/`compliance/`/`ai/`, and contract 10 synthetic market `xx` fitness test). | Must | [ADR-001](../../adr/ADR-001-market-agnostic-core.md), [ADR-002](../../adr/ADR-002-stack-pricing-and-standard-overrides.md) |
| `REQ-003` | Event-driven | **WHEN** a test registers a synthetic market `xx` using only a valid `xx.yaml` profile and an in-memory `MarketDataAdapter` stub wired via `bootstrap/`, **THE** system **SHALL** load `xx`, expose it via the market registry/loader, and return canonical data through the `MarketDataAdapter` port with zero edits to `core/`, `engines/`, `compliance/`, `ai/`, `application/`, or `api/`. | Must | [ADR-001](../../adr/ADR-001-market-agnostic-core.md) |
| `REQ-004` | Event-driven | **WHEN** the application starts, **THE** market profile loader **SHALL** load all `*.yaml` files from the configured markets directory, validate each against `agentkit/project/config/markets/market-profile.schema.json` (including `market_code == filename stem` and regex compilation), and expose immutable typed `MarketProfile` objects including `profile_version`, `effective_date`, `enabled`, `go_live`, and `regulatory_mode`. | Must | [ADR-001](../../adr/ADR-001-market-agnostic-core.md), [ADR-005](../../adr/ADR-005-production-grade-from-day-one.md) |
| `REQ-005` | Unwanted | **IF** any market YAML fails schema validation, has `market_code != filename`, sets `go_live: true` while `enabled: false`, OR sets `go_live: true` while any `TODO-legal` marker remains in `compliance_profile` or `legal_review_status != "approved"`, **THEN THE** market profile loader **SHALL** fail startup immediately with a clear, non-secret diagnostic error. | Must | [ADR-005](../../adr/ADR-005-production-grade-from-day-one.md) |
| `REQ-006` | Unwanted | **IF** a caller requests an unknown market, a market with `enabled: false` (in any environment), OR a market with `go_live: false` **WHILE** running in `APP_ENV=prod`, **THEN THE** API (`GET /api/v1/markets/{code}`) **SHALL** return an **identical `404 Not Found`** response (preventing enumeration of disabled/non-live markets) and omit that market from `GET /api/v1/markets`. | Must | [BASELINE.md](../../BASELINE.md), [deployment.md](../../architecture/deployment.md) |
| `REQ-007` | Ubiquitous | **THE** `core/canonical/` package **SHALL** define framework-agnostic, immutable canonical data models for `Underlying` (with survivorship fields `status`, `effective_start_date`, `effective_end_date`, `predecessor_id`), `OptionContract` (`option_type` `call`/`put`, `exercise_style`, `settlement_type`, `settlement_timing`, `multiplier`), `ChainSnapshot` (`iv_status` enum, `known_at_ts_utc`, `as_of_date`, `as_of_ts_utc`), `CorporateAction`, `CorporateEvent`, `Dividend`, and `RiskFreeRatePoint`/`RiskFreeCurve`, with zero vendor- or exchange-specific field names. | Must | [ADR-001](../../adr/ADR-001-market-agnostic-core.md), [data-architecture.md](../../architecture/data-architecture.md) |
| `REQ-008` | Ubiquitous | **THE** `core/ports/` package **SHALL** define typed `Protocol` interfaces for `MarketDataAdapter` (explicit `get_latest_chain()` plus historical methods `get_history`, `get_underlying_history`, `get_calendar`, `get_risk_free_curve`, `get_corporate_events`, `get_corporate_actions`, and `get_dividends`, **all** of which take `cutoff: datetime`), `Clock`, `CachePort`, `RateLimiterPort`, `MarketDataRepository`, `OutboxRepository`, and `AuditLogRepository`. | Must | [ADR-001](../../adr/ADR-001-market-agnostic-core.md) |
| `REQ-009` | Ubiquitous | **THE** `adapters/markets/` package **SHALL** provide `UsMarketDataAdapter` (split-vendor facade delegating to injected sub-clients, with recorded-fixture/in-memory stubs until `ADR-008` is `Accepted`) and disabled stubs `CaMarketDataAdapter` (`ca/`) and `IndiaMarketDataAdapter` (`india/`, `market_code="in"`) that raise `NotImplementedError` on data calls. | Must | [ADR-001](../../adr/ADR-001-market-agnostic-core.md), [ADR-003](../../adr/ADR-003-us-market-data-vendor.md) |
| `REQ-010` | Ubiquitous | **THE** database migrations (Alembic) **SHALL** create the `shared` schema tables (`shared.underlyings`, `shared.option_contracts`, `shared.chain_snapshots`, `shared.corporate_actions`, `shared.corporate_events`, `shared.dividends`, `shared.risk_free_curves`), with a non-null timezone-aware `known_at_ts_utc` (`TIMESTAMPTZ`) column on **every** point-in-time table (`chain_snapshots`, `corporate_actions`, `corporate_events`, `dividends`, `risk_free_curves`). | Must | [data-architecture.md](../../architecture/data-architecture.md) |
| `REQ-011` | Event-driven | **WHEN** reading point-in-time snapshots from `shared.chain_snapshots` for a given `(market_code, as_of_date, cutoff)`, **THE** repository **SHALL** return **only** the latest revision per `(contract_id, as_of_date)` with `known_at_ts_utc <= cutoff` (using `DISTINCT ON (contract_id, as_of_date) ... ORDER BY contract_id, as_of_date, known_at_ts_utc DESC`), excluding any revision with `known_at_ts_utc > cutoff`. | Must | [ADR-001](../../adr/ADR-001-market-agnostic-core.md), [data-architecture.md](../../architecture/data-architecture.md) |
| `REQ-012` | Ubiquitous | **THE** five PIT tables (`shared.chain_snapshots`, `shared.corporate_actions`, `shared.corporate_events`, `shared.dividends`, `shared.risk_free_curves`) **SHALL** all be **append-only**, each enforcing a `UNIQUE (<natural_key>, known_at_ts_utc)` revision key (with `shared.chain_snapshots` `PARTITION BY RANGE (as_of_date)` monthly and `UNIQUE (contract_id, as_of_date, known_at_ts_utc)`). PostgreSQL grants **SHALL** deny `UPDATE` and `DELETE` on **all five PIT tables** to both `app_api` and `app_worker` (and deny `INSERT` to `app_api`). `shared.underlyings` and `shared.option_contracts` **SHALL** allow `app_worker` `UPDATE` **only** on designated lifecycle columns (e.g., `status`, `effective_end_date`, `predecessor_id` / contract lifecycle columns; never identity/terms columns), and each lifecycle change **SHALL** carry a non-null `known_at_ts_utc`. | Must | [data-architecture.md](../../architecture/data-architecture.md) |
| `REQ-013` | Event-driven | **WHEN** a domain state change publishes an event, **THE** system **SHALL** assign a **client-generated UUID** (`event_id`) and persist the domain write and the `system.outbox_events` row (nullable `tenant_id`, `aggregate_type`, `aggregate_id`, `event_type`, `event_version`, `payload`, `headers` with `correlation_id`/`causation_id`, `occurred_at_utc`, `status='PENDING'`, `attempts=0`) in the **same** local PostgreSQL transaction **without using SQL `RETURNING`** (so `INSERT`-only roles without `SELECT` succeed); **IF** the transaction rolls back, **THEN** neither row **SHALL** be persisted. | Must | `CR-OUTBOX-001`, `CR-EDA-001` |
| `REQ-014` | Event-driven | **WHEN** the outbox relay (`app_relay`) polls `system.outbox_events`, **THE** relay **SHALL** provide **at-least-once** delivery using `event_id` as the idempotency key: claim `PENDING` rows whose `next_attempt_at_utc <= now` via `SELECT ... FOR UPDATE SKIP LOCKED` so concurrent relay instances never double-claim the same row, mark succeeded rows `PUBLISHED` with `published_at_utc`, retry failed rows with exponential backoff and incremented `attempts`, and transition rows exceeding `max_attempts` to `DEAD_LETTER` with `last_error` plus an audit record in `system.audit_log`. | Must | `CR-OUTBOX-001`, [deployment.md](../../architecture/deployment.md) |
| `REQ-015` | Ubiquitous | **THE** `system.audit_log` table **SHALL** live in the `system` schema (no tenant RLS), be `PARTITION BY RANGE (timestamp_utc)` (monthly) with nullable `tenant_id` and `profile_version` / `feature_version` columns; all inserts **SHALL** use **client-generated UUIDs** (`audit_id`) and **never use SQL `RETURNING`**; PostgreSQL grants **SHALL** restrict `app_api`, `app_worker`, and `app_relay` to **`INSERT` only** (denying `SELECT`, `UPDATE`, and `DELETE`). | Must | [ADR-005](../../adr/ADR-005-production-grade-from-day-one.md), [data-architecture.md](../../architecture/data-architecture.md) |
| `REQ-016` | Ubiquitous | **THE** `adapters/cache/` package **SHALL** provide Redis implementations of `CachePort` (TTL-bound, never a system of record) and `RateLimiterPort` (atomic fixed/sliding window), with optional key-prefix/tenant scoping and an injected `Clock` port for deterministic TTL/window evaluation. | Must | [ADR-002](../../adr/ADR-002-stack-pricing-and-standard-overrides.md), [data-architecture.md](../../architecture/data-architecture.md) |
| `REQ-017` | Ubiquitous | **THE** FastAPI service **SHALL** emit OpenTelemetry traces, metrics, and structured JSON logs (including `correlation_id` and `trace_id`, never logging secrets or raw credentials) and expose `GET /health/live`, `GET /health/ready`, `GET /api/v1/markets` (returning the `{"markets": [...]}` envelope), and `GET /api/v1/markets/{code}` matching a versioned OpenAPI v1 contract committed under `contracts/`. `GET /health/ready` **SHALL** return `503 Service Unavailable` **IF** PostgreSQL is unreachable, Redis is unreachable, market profiles failed to load, fewer than **2 future monthly partitions** exist for `shared.chain_snapshots` or `system.audit_log`, **OR** `APP_ENV=prod` and **zero** markets are live (`enabled: true` and `go_live: true`). | Must | `CR-API-001`, `standard-observability.md`, [nfrs.md](../../architecture/nfrs.md) |
| `REQ-018` | Ubiquitous | **THE** `app_api`, `app_worker`, and `app_relay` base roles **SHALL** be created in `M00a` with `NOBYPASSRLS` and least-privilege grants for `shared.*` and `system.*` (`app_relay` denied access to `shared.*`; `app_api` denied writes to `shared.*`; `app_api` and `app_worker` denied `SELECT`/`UPDATE`/`DELETE` on `system.audit_log` and `system.outbox_events`). | Must | [data-architecture.md](../../architecture/data-architecture.md) |
| `REQ-019` | Ubiquitous | **THE** system **SHALL** provide an idempotent partition-maintenance routine (callable by migrations and `app_worker` / scheduled job) that ensures monthly `RANGE` partitions exist for the current month and at least **3 months ahead** for both `shared.chain_snapshots` and `system.audit_log`. | Must | [data-architecture.md](../../architecture/data-architecture.md) |
| `REQ-020` | Event-driven | **WHEN** a pull request or push targets `main` modifying `backend/` or `contracts/`, **THE** repository **SHALL** run a minimal GitHub Actions workflow (`.github/workflows/backend-ci.yml`) executing `lint-imports`, `ruff`, `mypy`, and `pytest` (including `testcontainers` integration tests); full CI (SonarQube, security scans, frontend, IaC) remains in `M00e`. | Must | [ADR-005](../../adr/ADR-005-production-grade-from-day-one.md) |

## 6. Acceptance Criteria (`AC-xxx`)

### `AC-001` (links to `REQ-001`, `REQ-002`)
- **Given** the empty `M00a` Python package skeleton under `backend/src/options_copilot/`
- **When** `lint-imports` (contracts 1–8) and the AST architecture test (contract 9) are executed
- **Then** all contracts pass with exit code `0`, and `adapters/markets/india/` exists with `market_code == "in"`.

### `AC-002` (links to `REQ-002` — negative / boundary violation)
- **Given** a temporary test file in `api/` importing `options_copilot.adapters` (or in `core/` importing `fastapi`, or containing `if market_code == "us"`)
- **When** `lint-imports` and contract 9 run
- **Then** the check fails with a non-zero exit code identifying the violated contract (`#1`, `#8`, or `#9`).

### `AC-003` (links to `REQ-003`)
- **Given** a test fixture directory containing a valid `xx.yaml` (`market_code: xx`, `enabled: true`, `go_live: false`) and an in-memory `MarketDataAdapter` stub registered solely through `bootstrap/`
- **When** the synthetic market `xx` fitness test runs without modifying any file in `core/`, `engines/`, `compliance/`, `ai/`, `application/`, or `api/`
- **Then** `xx` is loaded, returned by the market registry, and `get_history` / `get_latest_chain` return canonical `ChainSnapshot` instances.

### `AC-004` (links to `REQ-004`, `REQ-005`)
- **Given** `us.yaml` (`enabled: true`, `go_live: false`, containing `TODO-legal`)
- **When** the market profile loader runs in `APP_ENV=dev`
- **Then** startup succeeds and returns a typed `MarketProfile` with `market_code="us"`, `profile_version="0.1.0"`, `enabled=True`, `go_live=False`, `regulatory_mode="education_only"`.

### `AC-005` (links to `REQ-005` — negative / `go_live` & filename violations)
- **Given** any of: (a) `bad.yaml` with `market_code: other`, (b) `us.yaml` with `enabled: false, go_live: true`, (c) `us.yaml` with `enabled: true, go_live: true` and `TODO-legal` present inside `compliance_profile`, or (d) `legal_review_status: "TODO-legal"` with `go_live: true`
- **When** the market profile loader initializes
- **Then** initialization raises a `MarketProfileValidationError` naming the offending file and field, and startup aborts.

### `AC-006` (links to `REQ-006` — market gate & identical `404` in `dev` vs `prod`)
- **Given** `us` (`enabled: true, go_live: false`), `ca` (`enabled: false, go_live: false`), and nonexistent `zz`
- **When** `GET /api/v1/markets` is called in `APP_ENV=dev`, **Then** `us` is returned and `ca` is omitted.
- **When** `GET /api/v1/markets/ca` and `GET /api/v1/markets/zz` are called in `APP_ENV=dev`, **Then** both return an **identical `404 Not Found`** status code and body schema/message.
- **When** `GET /api/v1/markets/us`, `GET /api/v1/markets/ca`, and `GET /api/v1/markets/zz` are called in `APP_ENV=prod`, **Then** all three return an **identical `404 Not Found`** response, and `GET /api/v1/markets` returns an empty envelope `{"markets": []}`.

### `AC-007` (links to `REQ-007`, `REQ-008`, `REQ-009`)
- **Given** `UsMarketDataAdapter` configured with a fixture sub-client and `CaMarketDataAdapter` / `IndiaMarketDataAdapter` stubs
- **When** `UsMarketDataAdapter.get_latest_chain` is called, it returns canonical `ChainSnapshot` models containing no raw vendor keys (e.g., no `O:` prefix or `CE`/`PE`); **When** `CaMarketDataAdapter.get_latest_chain` or `IndiaMarketDataAdapter.get_latest_chain` is called
- **Then** both raise `NotImplementedError` (and `IndiaMarketDataAdapter.market_code == "in"`).

### `AC-008` (links to `REQ-010`, `REQ-011` — `DISTINCT ON` `as_of` read rule)
- **Given** a real PostgreSQL 16 (`testcontainers`) database seeded with two revisions of the same `(contract_id="O_AAPL", as_of_date=2025-01-15)` in `shared.chain_snapshots`: rev1 (`known_at_ts_utc=2025-01-15T21:00Z`, `close=5.00`) and rev2 (`known_at_ts_utc=2025-01-16T12:00Z`, `close=5.10`)
- **When** `get_chain_snapshots(as_of_date=2025-01-15, cutoff=2025-01-15T22:00Z)` is called
- **Then** **only** rev1 (`close=5.00`) is returned; **When** `cutoff=2025-01-16T15:00Z`, **Then** **only** rev2 (`close=5.10`) is returned; **When** `cutoff=2025-01-15T20:00Z`, **Then** an empty result is returned.

### `AC-009` (links to `REQ-010`, `REQ-012` — all PIT tables append-only & lifecycle-only updates)
- **Given** seeded rows in **all five PIT tables** (`shared.chain_snapshots`, `shared.corporate_actions`, `shared.corporate_events`, `shared.dividends`, `shared.risk_free_curves`)
- **When** `app_worker` attempts `UPDATE` or `DELETE` on **any** of the five PIT tables, OR `app_api` attempts `INSERT`, `UPDATE`, or `DELETE` on any of them
- **Then** PostgreSQL rejects each statement with `InsufficientPrivilege` (`42501`); **When** `app_worker` inserts a duplicate `(<natural_key>, known_at_ts_utc)` into any PIT table, **Then** PostgreSQL rejects it with `UniqueViolation` (`23505`).
- **When** `app_worker` updates `status` + `effective_end_date` + `known_at_ts_utc` on `shared.underlyings` (or lifecycle columns + `known_at_ts_utc` on `shared.option_contracts`), **Then** the update succeeds; **When** `app_worker` attempts to update an immutable identity/terms column (e.g., `ticker`/`market_code` or `strike`/`expiry_date`) or omits/nulls `known_at_ts_utc`, **Then** PostgreSQL rejects the update (`42501` or `23502`/`23514`).

### `AC-010` (links to `REQ-013` — outbox transactional atomicity)
- **Given** a PostgreSQL 16 database and a unit of work that inserts a domain row (e.g., `shared.underlyings`) and calls `outbox_repo.add(event)` inside the same transaction
- **When** the transaction commits, **Then** both the domain row and the `system.outbox_events` row (`status='PENDING'`, `attempts=0`) exist; **When** an exception forces a rollback after `outbox_repo.add(event)`, **Then** **neither** row exists in PostgreSQL.

### `AC-011` (links to `REQ-014` — `SKIP LOCKED` relay, concurrency, retry, dead-letter & crash recovery)
- **Given** `PENDING` rows in `system.outbox_events`
- **When** two `app_relay` workers poll concurrently inside open transactions
- **Then** each row is claimed by **at most one** worker (`SKIP LOCKED` prevents double-claim).
- **When** the publisher raises an error on attempts 1..`max_attempts - 1`, **Then** `attempts` increments, `status` stays `PENDING`, and `next_attempt_at_utc` advances with exponential backoff.
- **When** the publisher fails on attempt `max_attempts`, **Then** `status` transitions to `DEAD_LETTER`, `last_error` is recorded, and an alert row is inserted into `system.audit_log`.
- **When** the relay **crashes after `publisher.publish(event)` succeeds but before `status` is updated to `PUBLISHED`** (simulated via exception/rollback right after publish), **Then** on the next poll the relay redelivers the event with the **same `event_id`**, the idempotent consumer deduplicates on `event_id` (exactly one applied side effect), and the row transitions to `PUBLISHED` with `published_at_utc` populated.

### `AC-012` (links to `REQ-013`, `REQ-015`, `REQ-018` — `INSERT`-only without `SELECT` / no `RETURNING`)
- **Given** a real PostgreSQL 16 database where `app_api` and `app_worker` have `INSERT` **without** `SELECT`, `UPDATE`, or `DELETE` on both `system.audit_log` and `system.outbox_events` (and `app_relay` has `INSERT` only on `system.audit_log`)
- **When** `audit_repo.append(...)` and `outbox_repo.add(...)` are invoked via `app_api` and `app_worker` (and `audit_repo.append(...)` via `app_relay`)
- **Then** each insert succeeds **without using `RETURNING`** and returns the client-generated UUID (`audit_id` / `event_id`); verifying the row via `app_migrator` confirms the exact UUID was stored.
- **When** `app_api`, `app_worker`, or `app_relay` executes `SELECT`, `UPDATE`, or `DELETE` on `system.audit_log` (or `app_api`/`app_worker` executes `SELECT`/`UPDATE`/`DELETE` on `system.outbox_events`), **Then** PostgreSQL rejects it with `InsufficientPrivilege` (`42501`).

### `AC-013` (links to `REQ-016` — Redis cache `PTTL` & injected `Clock`, no `sleep`)
- **Given** a real Redis instance (`testcontainers`) and **no `time.sleep`**
- **When** `CachePort.set(key, value, ttl_seconds=30)` is called, **Then** `get(key)` returns `value` and Redis `PTTL(key)` is strictly within `(0, 30_000]` ms.
- **When** unit tests advance the injected `Clock` past the TTL / rate-limit window, **Then** logical expiry / window reset behaves deterministically; **When** `RateLimiterPort.allow(key, limit=2, window_seconds=60)` is called 3 times within the same window, **Then** calls 1 and 2 return `True` and call 3 returns `False`.

### `AC-014` (links to `REQ-017` — health endpoints, `/api/v1/markets{/{code}}`, OpenAPI v1)
- **Given** the FastAPI app running with healthy PostgreSQL, Redis, loaded market profiles, and `>= 2` future monthly partitions
- **When** `GET /health/live`, `GET /health/ready`, `GET /api/v1/markets`, and `GET /api/v1/markets/us` (in `APP_ENV=dev`) are called
- **Then** all return `200 OK` and conform strictly to `contracts/openapi-v1.yaml` (verified by OpenAPI schema test).
- **When** PostgreSQL or Redis is unreachable, **OR** fewer than 2 future monthly partitions exist for `shared.chain_snapshots` or `system.audit_log`, **OR** `APP_ENV=prod` and zero markets have `enabled: true` and `go_live: true`, **Then** `GET /health/live` still returns `200 OK` while `GET /health/ready` returns `503 Service Unavailable`.

### `AC-015` (links to `REQ-019` — 3-month-ahead partition maintenance & month-boundary insert)
- **Given** the partition-maintenance routine runs with injected `Clock` at `2026-01-15T12:00:00Z`
- **Then** monthly partitions exist for `2026-01`, `2026-02`, `2026-03`, and `2026-04` (current + 3 months ahead) for both `shared.chain_snapshots` and `system.audit_log`; running the routine a second time is a no-op (idempotent).
- **When** rows are inserted across the month boundary at `2026-01-31T23:59:59Z` and `2026-02-01T00:00:00Z` (and `as_of_date = 2026-01-31` and `2026-02-01` for `shared.chain_snapshots`), **Then** both inserts succeed and land in their respective `2026_01` and `2026_02` child partitions.

### `AC-016` (links to `REQ-020` — minimal backend GitHub Actions workflow)
- **Given** `.github/workflows/backend-ci.yml` committed at the repository root
- **When** the workflow triggers on a push or pull request touching `backend/` or `contracts/`
- **Then** it runs `lint-imports`, `ruff` (check + format check), `mypy` (`--strict` on `core/`), and `pytest` (with `testcontainers` on a Docker-enabled runner) and fails the check on any non-zero exit code.

## 7. Non-Functional Requirements (NFRs)

| Category | Requirement | Target / Metric |
|---|---|---|
| Performance / Latency | `/health/live`, `/health/ready` | p50 `<= 30 ms`, p95 `<= 100 ms`, p99 `<= 250 ms` |
| Performance / Latency | `GET /api/v1/markets` (cached/in-memory) | p50 `<= 80 ms`, p95 `<= 250 ms` |
| Outbox Relay Lag | `PENDING` → `PUBLISHED` under normal load | p95 `<= 5 s` (alert `> 60 s` or any `DEAD_LETTER`) |
| Test Coverage | `standard-testing.md` | Line `>= 80%`, branch `>= 70%`, domain (`core/`) `>= 90%` |
| Determinism | `standard-testing.md` Rule 12 | No `time.sleep` in tests; injected `Clock` port; `testcontainers` Postgres 16 + Redis (never SQLite) |
| Auditability | `system.audit_log` immutability | Append-only, `INSERT`-only grants, partitioned by `timestamp_utc` |
| Code Quality | `ADR-002` | `ruff` clean, `mypy --strict` on `core/`, all 10 `import-linter`/architecture contracts passing |

## 8. Security & Tenancy

- **Authentication & Authorization:** `GET /health/live` and `GET /health/ready` are unauthenticated (returning status booleans only, zero secrets/stack traces). `GET /api/v1/markets` returns only public, non-sensitive market metadata; full Entra External ID JWT auth and RBAC middleware are added in `M00b-identity-tenancy`.
- **Multi-Tenancy (`CR-TENANT-001`):** `M00a` owns **only** `shared.*` (global market data, no `tenant_id`) and `system.*` (`nullable tenant_id`, no tenant RLS, isolated via `INSERT`-only grants). All `tenant.*` tables and RLS policies are deferred to `M00b`.
- **Secrets (`CR-SEC-002`):** Zero hardcoded credentials, connection strings, or API keys in code, migrations, tests, or OpenAPI contracts.
- **Database Least Privilege:** `app_api`, `app_worker`, and `app_relay` are `NOBYPASSRLS` with minimal grants; migrations execute as `app_migrator` only.
- **AI & RAG Boundaries:** Not applicable in `M00a` (no LLM calls or `pgvector` embeddings; implemented in `M00d` and `M01`).

## 9. Open Questions

| ID | Question | Owner | Status | Resolution |
|---|---|---|---|---|
| `Q-001` | Architecture docs in `agentkit/project/architecture/` (v0.2) are still `status: In Review` (`locked: false`). Confirm we should approve them before moving `M00a` to `design.md`. | Sagar Sadavarte | Resolved | Approved by human (human sets `status: Approved` directly on the architecture docs; agents never modify status to `Approved`). |
| `Q-002` | `module-map.md` v0.2 listed DB role creation (`app_api`, `app_worker`, `app_relay`) in `M00b`, while `M00a` requires grant-denial tests on `shared.chain_snapshots` and `system.audit_log`. Confirm creating the base `NOBYPASSRLS` roles + `shared.*`/`system.*` grants in `M00a`. | Sagar Sadavarte | Resolved | Base roles (`app_api`, `app_worker`, `app_relay`, `NOBYPASSRLS`) and `shared.*`/`system.*` grants move to `M00a`; `M00b` adds `tenant.*` grants, RLS, and pre-tenant `user_sub` policy. |
| `Q-003` | Should `GET /api/v1/markets/{code}` return `404 Not Found` or `403 Forbidden` when a market is `enabled: false` (or `go_live: false` in `prod`)? | Sagar Sadavarte | Resolved | Return an identical **`404 Not Found`** for unknown, disabled, and non-live (in `prod`) markets. |
| `Q-004` | Should `project.yaml` `modules:` and `M00a-platform-core/INDEX.md` be updated now (splitting `M00` into `M00a`–`M00e`)? | Sagar Sadavarte | Resolved | Updated `project.yaml`, created `M00a-platform-core/INDEX.md`, and moved base roles to `M00a` in `module-map.md`. |

## 10. Traceability

| Requirement | Acceptance Criteria | Priority |
|---|---|---|
| `REQ-001` | `AC-001` | Must |
| `REQ-002` | `AC-001`, `AC-002` | Must |
| `REQ-003` | `AC-003` | Must |
| `REQ-004` | `AC-004` | Must |
| `REQ-005` | `AC-004`, `AC-005` | Must |
| `REQ-006` | `AC-006` | Must |
| `REQ-007` | `AC-007` | Must |
| `REQ-008` | `AC-007` | Must |
| `REQ-009` | `AC-007` | Must |
| `REQ-010` | `AC-008`, `AC-009` | Must |
| `REQ-011` | `AC-008` | Must |
| `REQ-012` | `AC-009` | Must |
| `REQ-013` | `AC-010`, `AC-012` | Must |
| `REQ-014` | `AC-011` | Must |
| `REQ-015` | `AC-012` | Must |
| `REQ-016` | `AC-013` | Must |
| `REQ-017` | `AC-014` | Must |
| `REQ-018` | `AC-012` | Must |
| `REQ-019` | `AC-014`, `AC-015` | Must |
| `REQ-020` | `AC-016` | Must |

## Change Log

| Version | Date | Author | Summary |
|---|---|---|---|
| 0.1.0 | 2026-12-17 | Antigravity (draft for Sagar Sadavarte) | Initial EARS-style requirements draft for `M00a-platform-core` |
| 0.2.0 | 2026-12-17 | Antigravity (draft for Sagar Sadavarte) | Client-generated UUIDs / no `RETURNING`, 3-month-ahead partition maintenance (`REQ-019`/`AC-015`), all 5 PIT tables append-only + lifecycle-only updates on underlyings/contracts, outbox crash-recovery & idempotency, `PTTL`/injected `Clock` in `AC-013`, `/api/v1/markets/{code}` identical `404`, `/health/ready` `503` on `<2` future partitions or 0 live markets in `prod`, resolved `Q-001`–`Q-004` |
| 0.2.1 | 2026-12-17 | Antigravity (amendment for Sagar Sadavarte) | Aligned `REQ-008`/`AC-003`/`AC-007` (`get_latest_chain()` + `get_dividends()`, all historical methods take `cutoff`) and `REQ-017`/`AC-006` (`{"markets": [...]}` envelope) with `design.md` v0.3.0; added minimal backend CI workflow (`REQ-020`/`AC-016`, updating `NG-04`; full CI stays in `M00e`); set `status: In Review` |
