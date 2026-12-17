---
status: In Review
locked: false
version: 0.1
---
# Module Map (`M00–M05`)

> **First-release scope ("MVP"):** `M00–M05`. All modules are built inside one **Python 3.12 + FastAPI modular monolith** with enforced boundaries and production-grade quality from day one ([ADR-005](../adr/ADR-005-production-grade-from-day-one.md)).

## Module Dependency Diagram

```mermaid
flowchart BT
  M00["M00-platform\n(Core, Adapters, Pricing, Auth/Tenancy,\nOutbox, Audit, AI Gateway, Compliance Agent)"]
  M01["M01-historical-similarity\n(Similarity Engine + Historical Agent)"]
  M02["M02-option-analyzer\n(Greeks + Contract Liquidity & Pricing Profile\n+ Market & Volatility Agents)"]
  M03["M03-strategy-comparison\n(Side-by-Side + Conditional Scenarios)"]
  M04["M04-portfolio-exposure\n(Uploaded Portfolios/Journals + Greeks/Concentration\n+ Portfolio Agent)"]
  M05["M05-chat-explanations\n(Attribution Q&A + Education Agent)"]

  M01 --> M00
  M02 --> M00
  M03 --> M00
  M03 --> M01
  M03 --> M02
  M04 --> M00
  M04 --> M02
  M05 --> M00
  M05 --> M01
  M05 --> M02
  M05 --> M04
```

*Dependency rule:* Higher modules may depend only on published **internal service interfaces / domain contracts** of lower modules — never directly on another module's private tables or ORM models. `M00` depends on **no** higher module.

## Module Ownership Matrix

| Module | Responsibilities | Owned Data (Tables / Stores) | Owned APIs (Versioned OpenAPI) | Domain Events (via Outbox) | Agents Owned |
|---|---|---|---|---|---|
| **`M00-platform`** *(build first)* | Market profile loader & `enabled`/`go_live` gate; canonical data model; `MarketDataAdapter` port + `us` adapter (`ca`/`in` stubs); pricing/Greeks/IV engine (`py_vollib` European, `QuantLib` American); Entra External ID JWT auth + org-based tenancy (`X-Tenant-Id` + RLS) + RBAC/entitlements; transactional outbox + relay; Redis cache/rate limiter; internal AI gateway + `LLMProvider` port; **3-layer Compliance guardrail**; immutable AI/compliance/security audit log; OpenTelemetry + health checks; Terraform IaC & CI pipeline; Angular Dashboard Shell scaffold. | `organizations`, `org_memberships`, `entitlements`, `underlyings`, `option_contracts`, `chain_snapshots` (partitioned), `corporate_actions`, `corporate_events`, `dividends`, `risk_free_curves`, `outbox_events`, `audit_log` | `/health/live`, `/health/ready`, `/api/v1/auth/me`, `/api/v1/orgs`, `/api/v1/entitlements`, `/api/v1/markets`, `/api/v1/markets/{code}/chains` (delayed/EOD, if licensed) | `platform.org.created.v1`, `platform.tenant_mismatch.blocked.v1`, `platform.chain_snapshot.ingested.v1`, `compliance.verdict.recorded.v1` | **Compliance Agent** (Layer 3 judge + final reviewer; orchestration plumbing) |
| **`M01-historical-similarity`** | Versioned feature extraction (delta, IV Rank, DTE, trend regime, moneyness, earnings proximity); `pgvector` similarity index; point-in-time nearest-neighbor search; **unsampled** walk-forward outcome labeling (conservative stop-first rule); minimum-sample threshold enforcement (`insufficient history`); risk-factor attribution; reproducibility (seeds + feature version). | `feature_definitions`, `historical_feature_vectors` (`pgvector`), `walk_forward_outcomes`, `similarity_query_logs` (tenant-scoped) | `/api/v1/markets/{code}/similarity/query`, `/api/v1/markets/{code}/similarity/runs/{id}` | `similarity.features.indexed.v1`, `similarity.query.completed.v1` | **Historical Agent** (explains similarity distributions, risk factors, sample-size caveats) |
| **`M02-option-analyzer`** | Single-contract Greeks snapshot, IV Rank / Percentile, and transparent 0–100 **Contract Liquidity & Pricing Profile** (IV Rank, moneyness, liquidity, bid-ask spread, OI, volume — every component exposed; describes tradability/cost, not trade attractiveness). | `iv_rank_series`, `liquidity_profile_snapshots` | `/api/v1/markets/{code}/contracts/{id}/analysis` | `analyzer.profile.computed.v1` | **Market Agent** (regime/context), **Volatility Agent** (IV/skew/term-structure explanation) |
| **`M03-strategy-comparison`** | Typed multi-leg strategy definitions (fixing `legacy/simulated_trades.py` bugs: `long_call_butterfly` vs. true `jade_lizard`, `bull_put_spread`, `covered_call`/`put`, locked entry `contract_id`); educational side-by-side comparison (theta, vega, max loss, payoff metrics); **conditional scenario analysis** reporting target-hit vs. stop-hit **separately**, with optional blended view using **user-entered** hit rate labeled as *user's assumption* ([ADR-004](../adr/ADR-004-legacy-prototype-reuse.md)). Ranked comparisons with sample sizes (never a single pick). | `strategy_templates`, `conditional_scenario_runs` (tenant-scoped) | `/api/v1/markets/{code}/strategies/compare`, `/api/v1/markets/{code}/strategies/conditional` | `strategy.comparison.completed.v1` | *Reuses Compliance (M00) + Historical/Volatility agents as needed* |
| **`M04-portfolio-exposure`** *(gated by `allowed_features.portfolio_analytics`)* | Tenant-isolated upload/CRUD of user portfolios and trade journals (encrypted, user-deletable personal data); portfolio-level aggregated Greeks (delta, gamma, theta, vega) and concentration exposure by underlying/expiry/sector. Personalized **analytics** only — never personalized recommendations. | `portfolios`, `portfolio_positions`, `trade_journals` (all tenant-scoped + RLS + encrypted) | `/api/v1/portfolios`, `/api/v1/portfolios/{id}/positions`, `/api/v1/portfolios/{id}/exposure`, `/api/v1/journals` | `portfolio.uploaded.v1`, `portfolio.deleted.v1` | **Portfolio Agent** (explains aggregate Greeks & concentration) |
| **`M05-chat-explanations`** | Grounded Q&A over deterministic attribution (e.g., *"why is my call losing money?"* → spot/delta, IV/vega, theta attribution) and general options education; calls deterministic engines first, formats via slot-filled templates, runs 3-layer Compliance guardrail. | `chat_sessions`, `chat_messages` (tenant-scoped + RLS, user-deletable) | `/api/v1/chat/sessions`, `/api/v1/chat/sessions/{id}/messages` | `chat.response.delivered.v1` | **Education Agent** (plain-language options mechanics & attribution) |

## Agent Placement Summary

- **`M00-platform`:** Compliance agent + agent orchestration plumbing **only**.
- **`M01-historical-similarity`:** Historical agent.
- **`M02-option-analyzer`:** Market agent, Volatility agent.
- **`M04-portfolio-exposure`:** Portfolio agent.
- **`M05-chat-explanations`:** Education agent.

Every agent adheres strictly to `CR-AI-001` (deterministic engines calculate; AI explains) and passes all user-facing prose through `M00`'s 3-layer Compliance guardrail ([ADR-009](../adr/ADR-009-compliance-guardrail-design.md)).
