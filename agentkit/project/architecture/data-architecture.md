---
status: In Review
locked: false
version: 0.1
---
# Data Architecture

> Single **PostgreSQL 16 + `pgvector`** database storing both **shared/global canonical market data** and **tenant-scoped personal/organization data** (protected by **PostgreSQL Row-Level Security (RLS)** as defense-in-depth), plus the transactional outbox and immutable audit log. See [ADR-001](../adr/ADR-001-market-agnostic-core.md), [ADR-002](../adr/ADR-002-stack-pricing-and-standard-overrides.md), and [ADR-005](../adr/ADR-005-production-grade-from-day-one.md).

## Shared vs. Tenant-Scoped Data Boundary

```mermaid
flowchart TB
  subgraph Shared["Shared / Global Schema (No tenant_id; read-only for API requests)"]
    M1["underlyings\n(survivorship: status, effective_end_date)"]
    M2["option_contracts\n(canonical OCC / contract_id)"]
    M3["chain_snapshots\n(RANGE partitioned by as_of_date,\npoint-in-time immutable)"]
    M4["corporate_actions / corporate_events / dividends"]
    M5["risk_free_curves"]
    M6["feature_definitions\n(semver, schema hash)"]
    M7["historical_feature_vectors\n(pgvector, versioned, PIT)"]
    M8["walk_forward_outcomes\n(unsampled, stop-first)"]
  end

  subgraph Tenant["Tenant-Scoped Schema (NOT NULL tenant_id + Postgres RLS enforced)"]
    T1["organizations & org_memberships"]
    T2["entitlements"]
    T3["portfolios & portfolio_positions\n(encrypted personal data, user-deletable)"]
    T4["trade_journals\n(encrypted personal data, user-deletable)"]
    T5["similarity_query_logs & conditional_scenario_runs"]
    T6["chat_sessions & chat_messages"]
    T7["audit_log\n(append-only; AI, compliance, security)"]
    T8["outbox_events\n(CR-OUTBOX-001; SKIP LOCKED)"]
  end
```

*Why market data is shared/global:* Historical chains, option contracts, corporate events, and feature vectors are non-personal, market-wide datasets governed by vendor licensing ([ADR-008](../adr/ADR-008-us-vendor-contract.md)) — duplicating them per tenant would waste storage and break determinism. Access is gated by `market_code` (`enabled: true` / `go_live: true`), `data_delay_policy`, and the tenant's entitlements.

*Why `CR-RAG-001` applies:* If any future tenant-scoped document (e.g., user journal embeddings) is stored in `pgvector`, it **must** live in a separate tenant-scoped table with `NOT NULL tenant_id`, RLS enabled, and explicit `tenant_id` filtering on every vector query. `M01` `historical_feature_vectors` contains **only** shared market data.

## Core Entity-Relationship Diagram (High Level)

```mermaid
erDiagram
  UNDERLYINGS ||--o{ OPTION_CONTRACTS : has
  UNDERLYINGS ||--o{ CORPORATE_ACTIONS : has
  UNDERLYINGS ||--o{ CORPORATE_EVENTS : has
  UNDERLYINGS ||--o{ DIVIDENDS : has
  OPTION_CONTRACTS ||--o{ CHAIN_SNAPSHOTS : snapped_as
  CHAIN_SNAPSHOTS ||--o{ HISTORICAL_FEATURE_VECTORS : produces
  FEATURE_DEFINITIONS ||--o{ HISTORICAL_FEATURE_VECTORS : versions
  HISTORICAL_FEATURE_VECTORS ||--o{ WALK_FORWARD_OUTCOMES : labeled_by

  ORGANIZATIONS ||--o{ ORG_MEMBERSHIPS : contains
  ORGANIZATIONS ||--o{ ENTITLEMENTS : holds
  ORGANIZATIONS ||--o{ PORTFOLIOS : owns
  PORTFOLIOS ||--o{ PORTFOLIO_POSITIONS : contains
  ORGANIZATIONS ||--o{ TRADE_JOURNALS : owns
  ORGANIZATIONS ||--o{ CHAT_SESSIONS : owns
  CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains
  ORGANIZATIONS ||--o{ AUDIT_LOG : records
  ORGANIZATIONS ||--o{ OUTBOX_EVENTS : emits
```

## Key Table Specifications

### 1. Shared / Global Canonical Market Tables
- **`underlyings`:** `underlying_id` (UUID/surrogate), `market_code`, `ticker`, `instrument_class` (`equity|etf|index`), `currency`, `status` (`active|delisted|merged|renamed`), `effective_start_date`, `effective_end_date`, `predecessor_id`. *(Preserves delisted/merged underlyings for survivorship-free backtests.)*
- **`option_contracts`:** `contract_id` (canonical stable key, e.g., OCC 21-char), `underlying_id`, `market_code`, `option_type` (`call|put`), `strike` (`NUMERIC(14,4)`), `expiry_date`, `exercise_style` (`american|european`), `settlement_type` (`cash|physical`), `settlement_timing` (`AM|PM`), `multiplier` (`NUMERIC(12,4)`).
- **`chain_snapshots` (Point-in-Time & Partitioned):**
  - **Partitioning:** `PARTITION BY RANGE (as_of_date)` — monthly partitions for `us` (e.g., `chain_snapshots_2025_01`), sub-indexed on `(market_code, underlying_id, as_of_date)` and `(contract_id, as_of_date)`. *Scale-later:* graduate to **TimescaleDB** hypertables if volume outgrows native PostgreSQL 16 partitions ([ADR-005](../adr/ADR-005-production-grade-from-day-one.md)).
  - **Point-in-time immutability:** Columns include `snapshot_id`, `contract_id`, `market_code`, `as_of_date`, `as_of_ts_utc`, `known_at_ts_utc`, `bid`, `ask`, `last`, `close`, `mark`, `volume`, `open_interest`, `underlying_price`, `iv`, `iv_status` (`VALID|INVALID|BELOW_INTRINSIC|NO_CONVERGENCE`), `delta`, `gamma`, `theta`, `vega`, `rho`, `pricing_model_version`, `data_source`, `delay_minutes`, `market_data_hash`. Never overwrite historical snapshots with restated/backfilled values; append a new revision or record `known_at_ts_utc` so `as_of` queries reproduce exact point-in-time state.
- **`corporate_actions` / `corporate_events` / `dividends`:** All carry `known_at_ts_utc` (announcement timestamp) so `as_of` queries never see future unannounced splits, dividends, or earnings dates.
- **`risk_free_curves`:** `(market_code, as_of_date, tenor, rate, source, day_count_convention)`.

### 2. Versioned `pgvector` Feature Store (`M01`)
- **`feature_definitions`:** `feature_version` (semver, PK), `dimensions`, `feature_names` (JSONB), `normalization_spec` (JSONB), `code_hash`, `created_at_utc`.
- **`historical_feature_vectors`:** `vector_id`, `market_code`, `underlying_id`, `contract_id`, `as_of_date`, `feature_version` (FK), `embedding` (`vector(N)`), `raw_features` (JSONB: delta, iv_rank, dte, trend_regime, moneyness, earnings_proximity_days), `created_at_utc`.
  - **Versioning rule:** Changing feature math or normalization bumps `feature_version` and writes alongside previous versions — enabling reproducible queries and clean side-by-side backtests.
  - **Point-in-time filter:** Every similarity query **must** enforce `as_of_date <= query_as_of_date` and `feature_version = requested_version`.
  - **Indexing:** HNSW index on `embedding` (partitioned or filtered by `market_code, feature_version`; exact `m` / `ef_construction` and `ivfflat` comparison pinned in `M01` `design.md`).
- **`walk_forward_outcomes`:** `outcome_id`, `vector_id` (FK), `horizon_days`, `entry_date`, `exit_date`, `entry_contract_id` *(locked at entry — never re-ranked)*, `outcome_label` (`WIN|LOSS|TIMEOUT`), `return_pct`, `max_drawdown_pct`, `holding_days`, `stop_first_applied` (bool). Computed on **all unsampled** walk-forward paths.

### 3. Tenant-Scoped Tables & PostgreSQL RLS (`CR-TENANT-001`)
- Every tenant-scoped table includes `tenant_id UUID NOT NULL REFERENCES organizations(org_id)`.
- **RLS policy pattern (defense-in-depth behind the [ADR-005](../adr/ADR-005-production-grade-from-day-one.md) token-claim check):**
  - Application DB role has `NOBYPASSRLS`.
  - Every request transaction executes `SET LOCAL app.current_tenant_id = '<resolved_org_id>';` (derived strictly from authoritative IdP token claims + validated `X-Tenant-Id`).
  - Policy: `USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid)` and matching `WITH CHECK (...)`.
- **Encryption & user deletion (`M04`/`M05`):** Uploaded `portfolios`, `portfolio_positions`, `trade_journals`, and `chat_messages` are encrypted at rest (Azure-managed / CMK) and support hard/cryptographic user-initiated deletion.

### 4. Transactional Outbox (`CR-OUTBOX-001`, `CR-EDA-001`)
- **`outbox_events`:** `event_id` (UUID PK), `tenant_id` (UUID, nullable only for global system events like market ingestion), `aggregate_type`, `aggregate_id`, `event_type` (e.g., `platform.org.created.v1`), `event_version`, `payload` (JSONB), `headers` (JSONB: `correlation_id`, `causation_id`, `traceparent`), `occurred_at_utc`, `status` (`PENDING|PUBLISHED|DEAD_LETTER`), `attempts`, `next_attempt_at_utc`, `published_at_utc`, `last_error`.
- Written **in the same local PostgreSQL transaction** as the domain state change. Relayed by the outbox relay worker using `SELECT ... FOR UPDATE SKIP LOCKED`. Kafka broker is a scale-later relay target, not a schema change.

### 5. Immutable Audit Log (`CR-AI-001`, `ADR-005`, `ADR-007`, `ADR-009`)
- **`audit_log` (append-only, `PARTITION BY RANGE (timestamp_utc)`):**
  - Application role has `INSERT` and `SELECT` only — **no `UPDATE` or `DELETE` grants**.
  - Records: `audit_id`, `timestamp_utc`, `category` (`AI_OUTPUT|COMPLIANCE_VERDICT|SECURITY_TENANT_MISMATCH|ADMIN_ACTION`), `tenant_id`, `user_sub`, `correlation_id`, `market_code`, `profile_version`, `agent_name`, `provider`, `model_id`, `model_version`, `provider_request_id`, `prompt_template_id`, `prompt_version`, `prompt_hash`, `rubric_version`, `deterministic_input_ref`, `output_hash`, `verdict`, `triggered_rules` (JSONB), `usage_tokens` (JSONB), `latency_ms`, `status`, `details` (JSONB, redacted).

## Redis Usage (Ephemeral Only)
- Never a system of record. Stores hot delayed chain caches (TTL-bound, keyed by `mkt:{code}:chain:{underlying}:{date}`), per-tenant rate-limit counters (`rl:{tenant_id}:...`), and per-tenant LLM token budgets (`tok:{tenant_id}:...`).
