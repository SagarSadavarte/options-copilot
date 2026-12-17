---
status: In Review
locked: false
version: 0.2
---
# Module Map (`M00–M05`)

> **First-release scope ("MVP"):** `M00–M05`. All modules are built inside one **Python 3.12 + FastAPI modular monolith** with enforced boundaries and production-grade quality from day one ([ADR-005](../adr/ADR-005-production-grade-from-day-one.md)).
> To keep each specification reviewable and implementable via TDD, **`M00-platform` is split into five sequential spec units: `M00a → M00b → M00c → M00d → M00e`**, built before `M01`.

## `M00` Spec-Unit Build Order & Module Dependencies

```mermaid
flowchart TB
  subgraph M00["M00-platform (Build Order: a -> b -> c -> d -> e)"]
    direction LR
    M00a["M00a\nplatform-core"] --> M00b["M00b\nidentity-tenancy"]
    M00b --> M00c["M00c\npricing"]
    M00c --> M00d["M00d\nai-compliance"]
    M00d --> M00e["M00e\ninfra-ci-shell"]
  end

  M01["M01-historical-similarity\n(Similarity Engine + Historical Agent)"]
  M02["M02-option-analyzer\n(Greeks + Contract Liquidity & Pricing Profile\n+ Market & Volatility Agents)"]
  M03["M03-strategy-comparison\n(Side-by-Side + Conditional Scenarios)"]
  M04["M04-portfolio-exposure\n(Uploaded Portfolios/Journals + Greeks/Concentration\n+ Portfolio Agent)"]
  M05["M05-chat-explanations\n(Attribution Q&A + Education Agent)"]

  M00e --> M01
  M00e --> M02
  M01 --> M03
  M02 --> M03
  M02 --> M04
  M01 --> M05
  M02 --> M05
  M04 --> M05
```

*Dependency rule:* Higher modules may depend only on published **internal service interfaces / domain contracts** of lower modules — never directly on another module's private tables or ORM models. `M00` depends on **no** higher module.

## `M00-platform` Spec-Unit Breakdown (`M00a → M00b → M00c → M00d → M00e`)

| Spec Unit | Scope & Responsibilities | Key Artifacts / Tables / APIs |
|---|---|---|
| **`M00a-platform-core`** | Repo Python package skeleton (`bootstrap/` composition root, `core/`, `adapters/`, `application/`, `api/`), `import-linter` contracts & AST/synthetic-market `xx` test; market profile loader & `enabled`/`go_live`/`regulatory_mode` gate; canonical data model & port protocols; `MarketDataAdapter` port + `us` adapter facade (`ca`/`india` stubs; `market_code` stays `"in"`); `shared.*` canonical tables (all 5 PIT tables append-only with `known_at_ts_utc`, `chain_snapshots` partitioned + 3-month-ahead maintenance); `system.outbox_events` + at-least-once `SKIP LOCKED` relay; `system.audit_log` (append-only, partitioned, `INSERT`-only); **base DB roles (`app_api`, `app_worker`, `app_relay`, `NOBYPASSRLS`) + `shared.*`/`system.*` grants**; Redis cache/rate limiter; OpenTelemetry + `/health/live`, `/health/ready`, `/api/v1/markets`, `/api/v1/markets/{code}`. | `shared.underlyings`, `shared.option_contracts`, `shared.chain_snapshots`, `shared.corporate_actions`, `shared.corporate_events`, `shared.dividends`, `shared.risk_free_curves`, `system.outbox_events`, `system.audit_log`; base DB roles |
| **`M00b-identity-tenancy`** | Microsoft Entra External ID OIDC/JWKS verification ([ADR-006](../adr/ADR-006-identity-provider.md)); organization-based tenancy & idempotent auto-created single-member org; [ADR-005](../adr/ADR-005-production-grade-from-day-one.md) tenant-resolution rule (token claims authoritative; `X-Tenant-Id` selects only among token orgs; mismatch → `403` + `system.audit_log`); RBAC & entitlements; `tenant.*` grants on base roles, PostgreSQL RLS + pre-tenant `user_sub` policy for `org_memberships`; cross-tenant acceptance tests (API + DB/RLS). | `tenant.organizations`, `tenant.org_memberships`, `tenant.entitlements`; `/api/v1/auth/me`, `/api/v1/orgs`, `/api/v1/entitlements`; events: `platform.org.created.v1`, `platform.tenant_mismatch.blocked.v1` |
| **`M00c-pricing`** | `PricingEngine` port + dispatch by `exercise_style`; `py_vollib` (European) and `QuantLib` (American) adapters; discrete + continuous dividend handling; point-in-time risk-free curve lookup; IV solver with `iv_status` (`VALID\|INVALID\|BELOW_INTRINSIC\|NO_CONVERGENCE`, never cross-contract `ffill`); known-answer tests, `hypothesis` property tests, and 50k-row bulk `QuantLib` benchmark ([ADR-002](../adr/ADR-002-stack-pricing-and-standard-overrides.md)). | `adapters/pricing/`, pricing dispatch in `core/pricing/`, `/api/v1/markets/{code}/chains` (delayed/EOD, if licensed) |
| **`M00d-ai-compliance`** | `LLMProvider` port + Azure OpenAI adapter ([ADR-007](../adr/ADR-007-llm-provider-and-ai-gateway.md)); internal AI gateway (Redis token budgets, PII/secret redaction, schema validation); **3-layer Compliance guardrail** ([ADR-009](../adr/ADR-009-compliance-guardrail-design.md)): Layer 1 `{slot}` template emission → server slot-fill → reject unslotted numbers/tickers; Layer 2 regex pre-filter; Layer 3 fail-closed LLM classifier judge (`block → rewrite once → safe fallback`); **Compliance agent** + orchestration plumbing; inbound intent/prompt-injection classifier interface (for `M05`); safe fallback templates added to regression fixtures; audit logging with `profile_version`; repo + **held-out external** acceptance gate (0% leakage / ≤2% false blocks). | `ai/`, `compliance/`, `adapters/llm/`; event: `compliance.verdict.recorded.v1` |
| **`M00e-infra-ci-shell`** | Terraform IaC under `infra/` (`dev`/`staging`/`prod`: ACA `api`/`worker`/`outbox-relay`, Postgres 16 + `pgvector`, Redis, Key Vault, VNet/private endpoints, OTel, cost alerts); full GitHub Actions CI (`ruff`, `mypy`, `import-linter`, `pytest` + `testcontainers`, OpenAPI contract tests, security scans, **SonarQube** quality gate, `terraform validate/plan`); Angular Dashboard Shell scaffold from `ui-shell.json` (PKCE login, `AuthGuard`, `FeatureGuard`, org switcher). | `infra/terraform/`, `.github/workflows/`, `frontend/` shell, `contracts/` |

## Product Modules (`M01–M05`) Ownership Matrix

| Module | Responsibilities | Owned Data (Tables / Stores) | Owned APIs (Versioned OpenAPI) | Domain Events (via Outbox) | Agents Owned |
|---|---|---|---|---|---|
| **`M01-historical-similarity`** | Versioned feature extraction (delta, IV Rank, DTE, trend regime, moneyness, earnings proximity); `pgvector` similarity index; point-in-time nearest-neighbor search (`walk_forward_outcomes.exit_date <= query_as_of` AND `known_at_ts_utc <= cutoff`); **unsampled** walk-forward outcome labeling (stop-first rule); minimum-sample threshold (`insufficient history`); risk-factor attribution; reproducibility (seeds + feature version). | `shared.feature_definitions`, `shared.historical_feature_vectors` (`pgvector`), `shared.walk_forward_outcomes`, `tenant.similarity_query_logs` | `/api/v1/markets/{code}/similarity/query`, `/api/v1/markets/{code}/similarity/runs/{id}` | `similarity.features.indexed.v1`, `similarity.query.completed.v1` | **Historical Agent** |
| **`M02-option-analyzer`** | Single-contract Greeks snapshot, IV Rank / Percentile, and transparent 0–100 **Contract Liquidity & Pricing Profile** (all components exposed; describes tradability/cost, not trade attractiveness). | `shared.iv_rank_series`, `shared.liquidity_profile_snapshots` | `/api/v1/markets/{code}/contracts/{id}/analysis` | `analyzer.profile.computed.v1` | **Market Agent**, **Volatility Agent** |
| **`M03-strategy-comparison`** | Typed multi-leg strategy definitions (fixing `legacy/simulated_trades.py` bugs: `long_call_butterfly` vs. true `jade_lizard`, `bull_put_spread`, `covered_call`/`put`, locked entry `contract_id`); side-by-side comparison; **conditional scenario analysis** reporting target-hit vs. stop-hit **separately**, optional blended view using **user-entered** hit rate labeled as *user's assumption* ([ADR-004](../adr/ADR-004-legacy-prototype-reuse.md)). Ranked comparisons with sample sizes (never a single pick). | `shared.strategy_templates`, `tenant.conditional_scenario_runs` | `/api/v1/markets/{code}/strategies/compare`, `/api/v1/markets/{code}/strategies/conditional` | `strategy.comparison.completed.v1` | *Reuses Compliance + Historical/Volatility agents* |
| **`M04-portfolio-exposure`** *(gated by `allowed_features.portfolio_analytics`)* | Tenant-isolated upload/CRUD of user portfolios and trade journals (encrypted, user-deletable personal data); portfolio-level aggregated Greeks and concentration exposure. Personalized **analytics** only — never personalized recommendations. | `tenant.portfolios`, `tenant.portfolio_positions`, `tenant.trade_journals` | `/api/v1/portfolios`, `/api/v1/portfolios/{id}/positions`, `/api/v1/portfolios/{id}/exposure`, `/api/v1/journals` | `portfolio.uploaded.v1`, `portfolio.deleted.v1` | **Portfolio Agent** |
| **`M05-chat-explanations`** | Inbound user-question classification + prompt-injection handling; grounded Q&A over deterministic attribution (delta/IV/theta) and options education; deterministic engines → `{slot}` templates → server fill → 3-layer Compliance guardrail. | `tenant.chat_sessions`, `tenant.chat_messages` | `/api/v1/chat/sessions`, `/api/v1/chat/sessions/{id}/messages` | `chat.response.delivered.v1` | **Education Agent** |

## Agent Placement Summary

- **`M00d-ai-compliance`:** Compliance agent + agent orchestration plumbing **only**.
- **`M01-historical-similarity`:** Historical agent.
- **`M02-option-analyzer`:** Market agent, Volatility agent.
- **`M04-portfolio-exposure`:** Portfolio agent.
- **`M05-chat-explanations`:** Education agent.
