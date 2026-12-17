---
status: In Review
locked: false
version: 0.2
---
# Non-Functional Requirements (NFRs)

> Production-grade targets for the first release (`M00–M05`, `stage: production`; see [ADR-005](../adr/ADR-005-production-grade-from-day-one.md)). Targets marked `TODO-verify` should be validated against the first `M00`/`M01` load benchmark before external launch.

## 1. Latency Targets (per Endpoint Class)

Measured at the FastAPI ingress via OpenTelemetry histograms (excluding client network):

| Endpoint Class | Examples | p50 Target | p95 Target | p99 Target | Hard Timeout |
|---|---|---|---|---|---|
| **Health & Auth/Session** | `/health/live`, `/health/ready`, `/api/v1/auth/me`, `/api/v1/entitlements` | `<= 30 ms` | `<= 100 ms` | `<= 250 ms` | `2 s` |
| **Deterministic Lookup (Cached/Indexed)** | `/api/v1/markets`, `/api/v1/markets/{code}/chains`, `/api/v1/portfolios` | `<= 80 ms` | `<= 250 ms` | `<= 600 ms` | `5 s` |
| **Deterministic Compute (Single/Batch)** | `M02` contract analysis (Greeks + Liquidity Profile), `M03` strategy comparison, `M04` portfolio exposure | `<= 200 ms` | `<= 600 ms` | `<= 1.5 s` | `10 s` |
| **Similarity Search (`M01`, Deterministic Only)** | `pgvector` HNSW top-N PIT query + unsampled outcome stats | `<= 250 ms` | `<= 800 ms` | `<= 2.0 s` | `10 s` |
| **AI-Explained Endpoint (1 LLM Call + Layer 3 Judge)** | `M01` with Historical agent prose, `M05` chat message (happy path) | `<= 2.5 s` | `<= 6.0 s` | `<= 10.0 s` | `15 s` *(degrades to deterministic fallback)* |
| **AI-Explained Endpoint (With 1 Rewrite)** | Layer 2/3 `BLOCK` → single rewrite → re-judge | `<= 5.0 s` | `<= 10.0 s` | `<= 14.0 s` | `18 s` *(degrades to deterministic fallback)* |

*Note:* If the AI gateway exceeds the soft timeout on Layer 1 or Layer 3, the request returns the deterministic payload with the safe fallback template ([ai-and-compliance-flow.md](ai-and-compliance-flow.md)) rather than failing the user's entire request.

## 2. Backfill & Ingestion Throughput

| Workload | Target | Notes |
|---|---|---|
| **Daily EOD / Delayed Chain Ingestion (`us`)** | Complete within **15 minutes** of vendor T+0/T+1 availability | Covers active equity/ETF/index universe (~500–2,000+ liquid underlyings for first release; `TODO-verify` exact universe size). |
| **Bulk Historical IV/Greeks (`QuantLib`)** | **`TODO-verify`** *(pending `M00c` 50k-row benchmark per [ADR-002](../adr/ADR-002-stack-pricing-and-standard-overrides.md))* | Reuses `QuantLib` term structures per `(underlying, as_of_date)` and caches immutably by `(contract_id, as_of_date, model_version, market_data_hash)`. Do not commit a numeric throughput figure until benchmarked. |
| **Full Multi-Year Backfill (`M01`, 5–10+ yrs)** | Complete initial backfill within **24–48 hours** of compute as an isolated resumable ACA Job | Idempotent batch checkpoints per `(market_code, as_of_date)`; never blocks `options-copilot-api`. |
| **Outbox Relay Lag** | p95 `<= 5 seconds` from DB commit to publish | Alert if `PENDING` count grows monotonically or lag exceeds `60 s`, or any row enters `DEAD_LETTER`. |

## 3. Availability, RPO & RTO

| Metric | First-Release Target (`prod`) | Notes |
|---|---|---|
| **API Availability (Monthly SLO)** | **99.5%** (~3.6 hrs/month error budget) | Single-region Azure Container Apps + Zone-Redundant PostgreSQL Flexible Server. *Scale-later:* 99.9%+ with multi-region. |
| **Scheduled Maintenance** | Off-market hours (weekends / US non-trading hours) with zero-downtime rolling ACA revisions | Expand-and-contract Alembic migrations only (no breaking schema drops during rollout). |
| **RPO (Recovery Point Objective)** | **`<= 15 minutes`** | PostgreSQL Flexible Server automated backups + Point-in-Time Restore (PITR) WAL archiving. |
| **RTO (Recovery Time Objective)** | **`<= 2 hours`** | Re-provision via Terraform IaC + restore PostgreSQL from PITR snapshot. Tested via quarterly restore drill. |

## 4. Data Retention & Privacy

| Data Category | Retention Policy | Notes |
|---|---|---|
| **Shared Market Data (`chain_snapshots`, `events`, `dividends`)** | Indefinite (subject to vendor contract) | **Must honor vendor termination/deletion clauses** in [ADR-008](../adr/ADR-008-us-vendor-contract.md) (`TODO-legal`). |
| **Historical Feature Vectors & Outcomes** | Retain active `feature_version` + 1 prior version; archive older versions after 180 days **ONLY if unreferenced** | **Invariant:** **Never archive or delete any `feature_version` referenced by `system.audit_log`** (enforced via FK / archival pre-check so audited similarity queries remain reproducible). |
| **Uploaded Portfolios, Journals & Chat (`M04`/`M05`)** | Retained until **user deletes** or account closes; deleted within **30 days** from live storage (backup expiry documented) | Tenant-isolated, encrypted personal data ([BASELINE.md](../BASELINE.md); `TODO-legal` for GDPR/CCPA/PIPEDA/DPDP). |
| **Immutable Audit Log (`system.audit_log`)** | Minimum **5–7 years** (hot 1 year, cold archive 4–6 years) | `TODO-legal`: confirm exact retention period with counsel for US/CA/IN financial-analytics auditability. Append-only (`app_api` `INSERT`-only); no user edits/deletes (store redacted hashes/refs, not raw unredacted secrets). |
| **Outbox Events (`outbox_events`)** | Retain `PUBLISHED` rows for **14–30 days**, then archive/purge; retain `DEAD_LETTER` until manually resolved | Keeps `SKIP LOCKED` table small and fast. |
| **Telemetry (OTel traces/logs)** | Logs: 30–90 days; Traces: 14–30 days; Metrics: 13 months | Never log JWTs, API keys, raw passwords, or unredacted personal journal contents. |

## 5. Cost Guardrails (First Release — 50–100 Active Users)

> **Pricing disclaimer:** Exact vendor and Azure SKUs are `verify at signup` / `TODO-verify`; thresholds below are operational **guardrails**, not vendor quotes.

- **Per-tenant LLM token budgets (Redis):**
  - Free tier (5 analyses/day): hard cap on daily analyses **and** daily input/output tokens.
  - Paid tiers: configurable monthly token/request budgets in `entitlements` (soft alert at 80%, graceful fallback to deterministic-only at 100%).
- **Rewrite cap = 1:** Strictly caps worst-case LLM cost per user request (at most 2 generation + 2 judge calls; happy path is 1 generation + 1 judge call).
- **Deterministic caching:** Cache delayed/EOD chains in Redis (TTL 5–15 min for delayed, 24h for EOD) and persist computed IV/Greeks immutably in PostgreSQL — never re-solve `QuantLib` for an unchanged `(contract_id, as_of_date, model_version)`.
- **No idle scale-later infra:** Do not provision AKS, Kafka clusters, multi-region replicas, or GPU nodes until capacity metrics justify them ([ADR-005](../adr/ADR-005-production-grade-from-day-one.md)).
- **Cloud budget alerts:** Configure Azure Cost Management alerts at 50%, 80%, and 100% of monthly `dev`/`staging`/`prod` budgets via Terraform.

## 6. Security & Compliance Quality Bars

- **Compliance guardrail (held-out human-authored test set, [ADR-009](../adr/ADR-009-compliance-guardrail-design.md)):** **0% advice leakage** on block set, **≤ 2% false blocks** on allow set.
- **Cross-tenant isolation:** 100% of cross-tenant acceptance tests pass (spoofed `X-Tenant-Id` → `403` + `system.audit_log`; direct DB/RLS isolation on `app_api` `NOBYPASSRLS`; pre-tenant `user_sub` policy on `org_memberships`).
- **Admin cross-tenant access (break-glass only):** No permanent `BYPASSRLS` or standing cross-tenant access for support/admin accounts. Admin cross-tenant reads are permitted **only via an audited, time-boxed break-glass role (`app_break_glass`)** requiring an incident/ticket reference, explicit approval, automatic expiry, and an immutable `BREAK_GLASS` entry in `system.audit_log`.
- **Test coverage (`standard-testing.md`):** Line `>= 80%`, branch `>= 70%`, domain layer `>= 90%` (enforced via SonarQube quality gate).
- **Zero critical/high unmitigated CVEs** in container images or Python/npm dependencies on release.
