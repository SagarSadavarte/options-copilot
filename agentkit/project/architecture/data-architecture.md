---
status: In Review
locked: false
version: 0.2
---
# Data Architecture

> Single **PostgreSQL 16 + `pgvector`** database organized into **three explicit schemas**: `shared` (global canonical market data), `tenant` (organization-scoped data protected by **PostgreSQL RLS** as defense-in-depth), and `system` (`audit_log` and `outbox_events`, nullable `tenant_id`, no tenant RLS). See [ADR-001](../adr/ADR-001-market-agnostic-core.md), [ADR-002](../adr/ADR-002-stack-pricing-and-standard-overrides.md), and [ADR-005](../adr/ADR-005-production-grade-from-day-one.md).

## Three-Schema Boundary (`shared` vs. `tenant` vs. `system`)

```mermaid
flowchart TB
  subgraph Shared["shared schema (Global; no tenant_id; read-only for app_api)"]
    M1["shared.underlyings\n(survivorship: status, effective_end_date)"]
    M2["shared.option_contracts\n(canonical OCC / contract_id)"]
    M3["shared.chain_snapshots\n(RANGE partitioned by as_of_date,\nappend-only revisions)"]
    M4["shared.corporate_actions / corporate_events / dividends"]
    M5["shared.risk_free_curves"]
    M6["shared.feature_definitions\n(semver, schema hash)"]
    M7["shared.historical_feature_vectors\n(pgvector, versioned, PIT)"]
    M8["shared.walk_forward_outcomes\n(unsampled, stop-first)"]
  end

  subgraph Tenant["tenant schema (NOT NULL tenant_id + Postgres RLS enforced)"]
    T1["tenant.organizations & org_memberships\n(+ pre-tenant user_sub lookup policy)"]
    T2["tenant.entitlements"]
    T3["tenant.portfolios & portfolio_positions\n(encrypted personal data, user-deletable)"]
    T4["tenant.trade_journals\n(encrypted personal data, user-deletable)"]
    T5["tenant.similarity_query_logs & conditional_scenario_runs"]
    T6["tenant.chat_sessions & chat_messages"]
  end

  subgraph System["system schema (Nullable tenant_id; NO tenant RLS; least-privilege grants)"]
    S1["system.audit_log\n(append-only; app_api INSERT-only;\nAI, compliance, security)"]
    S2["system.outbox_events\n(CR-OUTBOX-001; app_relay SKIP LOCKED)"]
  end
```

*Why market data is shared/global:* Historical chains, option contracts, corporate events, and feature vectors are non-personal, market-wide datasets governed by vendor licensing ([ADR-008](../adr/ADR-008-us-vendor-contract.md)). Access is gated by `market_code` (`enabled`/`go_live`), `data_delay_policy`, and entitlements.

*Why `audit_log` and `outbox_events` live in `system` (not `tenant`):* Pre-tenant or cross-cutting events (e.g., `403` tenant-mismatch security alerts, global market-data ingestion events, and outbox relay polling across all orgs) either have a nullable `tenant_id` or must not be gated by a single tenant's RLS session context. Isolation is enforced via strict PostgreSQL role grants instead (`app_api` is `INSERT`-only on `system.audit_log` and cannot read other tenants' audit rows).

## Separate Database Roles (Least Privilege)

| DB Role | Attributes | `shared.*` | `tenant.*` | `system.audit_log` | `system.outbox_events` |
|---|---|---|---|---|---|
| **`app_api`** | `NOBYPASSRLS` | `SELECT` only | RLS-scoped `SELECT/INSERT/UPDATE/DELETE` (plus pre-tenant `user_sub` policy on `org_memberships`) | **`INSERT` only** *(no `SELECT`/`UPDATE`/`DELETE`)* | `INSERT` only *(inside domain tx)* |
| **`app_worker`** | `NOBYPASSRLS` | `SELECT/INSERT/UPDATE` (append-only on `chain_snapshots`) | No access to user personal tables | `INSERT` only | `INSERT` only |
| **`app_relay`** | `NOBYPASSRLS` | No access | No access | `INSERT` only *(dead-letter / relay alerts)* | `SELECT/UPDATE` (`FOR UPDATE SKIP LOCKED`) |
| **`app_migrator`** *(CI/deploy only)* | Schema owner | DDL (Alembic) | DDL (Alembic) | DDL (Alembic) | DDL (Alembic) |
| **`app_break_glass`** *(emergency only)* | Audited, time-boxed | Read-only | Read-only (ticket + expiry required; see [nfrs.md](nfrs.md)) | `SELECT` only | `SELECT` only |

## Core Entity-Relationship Diagram (High Level)

```mermaid
erDiagram
  UNDERLYINGS ||--o{ OPTION_CONTRACTS : has
  UNDERLYINGS ||--o{ CORPORATE_ACTIONS : has
  UNDERLYINGS ||--o{ CORPORATE_EVENTS : has
  UNDERLYINGS ||--o{ DIVIDENDS : has
  OPTION_CONTRACTS ||--o{ CHAIN_SNAPSHOTS : revisions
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
```

*(Plus `system.audit_log` and `system.outbox_events` referencing `tenant_id` as nullable UUID without RLS.)*

## Key Table Specifications

### 1. `shared` Schema — Canonical Market Data & Append-Only Revisions
- **`shared.underlyings`:** `underlying_id`, `market_code`, `ticker`, `instrument_class` (`equity|etf|index`), `currency`, `status` (`active|delisted|merged|renamed`), `effective_start_date`, `effective_end_date`, `predecessor_id`. *(Preserves delisted/merged underlyings for survivorship-free backtests.)*
- **`shared.option_contracts`:** `contract_id` (canonical stable key, e.g., OCC 21-char), `underlying_id`, `market_code`, `option_type` (`call|put`), `strike` (`NUMERIC(14,4)`), `expiry_date`, `exercise_style` (`american|european`), `settlement_type` (`cash|physical`), `settlement_timing` (`AM|PM`), `multiplier` (`NUMERIC(12,4)`).
- **`shared.chain_snapshots` (Partitioned & Append-Only Revisions):**
  - **Partitioning:** `PARTITION BY RANGE (as_of_date)` — monthly partitions for `us` (e.g., `chain_snapshots_2025_01`), indexed on `(market_code, underlying_id, as_of_date)` and `(contract_id, as_of_date)`. *Scale-later:* graduate to **TimescaleDB** hypertables if volume outgrows native PostgreSQL 16 partitions.
  - **Append-only revision key:** `UNIQUE (contract_id, as_of_date, known_at_ts_utc)` *(includes partition key `as_of_date`)*. Existing rows are **never updated or overwritten** with restated/backfilled vendor values; a vendor correction is inserted as a new row with a newer `known_at_ts_utc`.
  - **Point-in-time read rule:** Every `as_of` read **must** take the **latest revision with `known_at_ts_utc <= cutoff`**:
    ```sql
    SELECT DISTINCT ON (contract_id, as_of_date) *
    FROM shared.chain_snapshots
    WHERE market_code = :market_code
      AND as_of_date = :as_of_date
      AND known_at_ts_utc <= :cutoff
    ORDER BY contract_id, as_of_date, known_at_ts_utc DESC;
    ```
  - Columns: `snapshot_id`, `contract_id`, `market_code`, `as_of_date`, `as_of_ts_utc`, `known_at_ts_utc`, `bid`, `ask`, `last`, `close`, `mark`, `volume`, `open_interest`, `underlying_price`, `iv`, `iv_status` (`VALID|INVALID|BELOW_INTRINSIC|NO_CONVERGENCE`), `delta`, `gamma`, `theta`, `vega`, `rho`, `pricing_model_version`, `data_source`, `delay_minutes`, `market_data_hash`.
- **`shared.corporate_actions` / `shared.corporate_events` / `shared.dividends`:** All carry `known_at_ts_utc` (announcement/ingestion timestamp) so `as_of` queries filter `known_at_ts_utc <= cutoff` and never see future unannounced splits, dividends, or earnings dates.
- **`shared.risk_free_curves`:** `(market_code, as_of_date, tenor, rate, source, day_count_convention, known_at_ts_utc)`.

### 2. `shared` Schema — Versioned `pgvector` Feature Store (`M01`)
- **`shared.feature_definitions`:** `feature_version` (semver, PK), `dimensions`, `feature_names` (JSONB), `normalization_spec` (JSONB), `code_hash`, `created_at_utc`.
- **`shared.historical_feature_vectors`:** `vector_id`, `market_code`, `underlying_id`, `contract_id`, `as_of_date`, `known_at_ts_utc`, `feature_version` (FK), `embedding` (`vector(N)`), `raw_features` (JSONB: delta, iv_rank, dte, trend_regime, moneyness, earnings_proximity_days), `created_at_utc`.
  - **Versioning rule:** Changing feature math or normalization bumps `feature_version` and writes alongside previous versions. **Never archive/delete any `feature_version` referenced by `system.audit_log`** (see [nfrs.md](nfrs.md)).
- **`shared.walk_forward_outcomes`:** `outcome_id`, `vector_id` (FK), `horizon_days`, `entry_date`, `exit_date`, `known_at_ts_utc`, `entry_contract_id` *(locked at entry — never re-ranked)*, `outcome_label` (`WIN|LOSS|TIMEOUT`), `return_pct`, `max_drawdown_pct`, `holding_days`, `stop_first_applied` (bool). Computed on **all unsampled** walk-forward paths.
- **Mandatory `M01` Point-in-Time / Anti-Leakage Query Filter:**
  - Every similarity query **MUST** filter:
    1. `historical_feature_vectors.as_of_date <= query_as_of`
    2. `historical_feature_vectors.known_at_ts_utc <= cutoff`
    3. **`walk_forward_outcomes.exit_date <= query_as_of`** *(an outcome that exited *after* `query_as_of` was not yet known on `query_as_of`!)*
    4. **`walk_forward_outcomes.known_at_ts_utc <= cutoff`**
  - **Required `M01` leakage test:** `test_should_exclude_outcomes_exiting_after_query_as_of_and_late_known_at` — seeds (a) a setup with `entry_date < query_as_of < exit_date` and (b) a restated snapshot/outcome with `as_of_date <= query_as_of` but `known_at_ts_utc > cutoff`, asserting **both** are excluded from the similarity result set and outcome stats.

### 3. `tenant` Schema — RLS & Pre-Tenant Lookup Policy (`CR-TENANT-001`)
- Every table in `tenant.*` includes `tenant_id UUID NOT NULL REFERENCES tenant.organizations(org_id)` and has `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`.
- **Standard tenant RLS policy** (defense-in-depth behind [ADR-005](../adr/ADR-005-production-grade-from-day-one.md) token-claim resolution):
  - Request transaction runs `SET LOCAL app.current_tenant_id = '<resolved_org_id>';`
  - Policy: `USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid)` and matching `WITH CHECK (...)`.
- **Pre-tenant RLS policy on `tenant.org_memberships` (for login / org lookup by `user_sub`):**
  - Before `app.current_tenant_id` is resolved (e.g., `/api/v1/auth/me` or auto-provisioning a user's single-member org on first login), the auth middleware runs `SET LOCAL app.current_user_sub = '<jwt_sub>';`
  - A dedicated policy on `tenant.org_memberships` permits `SELECT` only on rows where `user_sub = current_setting('app.current_user_sub', true)` (when `app.current_tenant_id` is unset), ensuring a user can **only** see their own org memberships without relaxing RLS on any other tenant table.
- **Encryption & user deletion (`M04`/`M05`):** Uploaded `portfolios`, `portfolio_positions`, `trade_journals`, and `chat_messages` are encrypted at rest and support user-initiated deletion.

### 4. `system` Schema — Transactional Outbox & Immutable Audit Log
- **`system.outbox_events` (`CR-OUTBOX-001`, `CR-EDA-001`):** `event_id` (UUID PK), `tenant_id` (UUID, **nullable**), `aggregate_type`, `aggregate_id`, `event_type`, `event_version`, `payload` (JSONB), `headers` (JSONB: `correlation_id`, `causation_id`, `traceparent`), `occurred_at_utc`, `status` (`PENDING|PUBLISHED|DEAD_LETTER`), `attempts`, `next_attempt_at_utc`, `published_at_utc`, `last_error`.
  - Written in the same local PostgreSQL transaction as the domain state change. Polled by `app_relay` using `SELECT ... FOR UPDATE SKIP LOCKED`. Kafka broker is a scale-later relay target, not a schema change.
- **`system.audit_log` (append-only, `PARTITION BY RANGE (timestamp_utc)`):**
  - `app_api`, `app_worker`, and `app_relay` have **`INSERT` only** — no `UPDATE` or `DELETE` grants.
  - Columns: `audit_id`, `timestamp_utc`, `category` (`AI_OUTPUT|COMPLIANCE_VERDICT|SECURITY_TENANT_MISMATCH|ADMIN_ACTION|BREAK_GLASS`), `tenant_id` (UUID, **nullable**), `user_sub`, `correlation_id`, `market_code`, `profile_version`, `feature_version` *(nullable; populated for `M01` queries so referenced versions are never archived)*, `agent_name`, `provider`, `model_id`, `model_version`, `provider_request_id`, `prompt_template_id`, `prompt_version`, `prompt_hash`, `rubric_version`, `deterministic_input_ref`, `output_hash`, `verdict`, `triggered_rules` (JSONB), `usage_tokens` (JSONB), `latency_ms`, `status`, `details` (JSONB, redacted).

## Redis Usage (Ephemeral Only)
- Never a system of record. Stores hot delayed chain caches (TTL-bound, `mkt:{code}:chain:{underlying}:{date}`), per-tenant rate-limit counters (`rl:{tenant_id}:...`), and per-tenant LLM token budgets (`tok:{tenant_id}:...`).
