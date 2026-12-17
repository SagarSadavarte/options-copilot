---
status: In Review
locked: false
version: 0.1
---
# options-copilot — Current State (BASELINE)

> [!IMPORTANT]
> Keep `locked: false` until `M00-platform` specs are approved. Once architecture and `M00-platform` specs are approved, a human sets `status: Approved` and `locked: true`, and treats
> `agentkit/project/architecture/` and this file as **LOCKED AND AUTHORITATIVE**.
> Only a human may set `status: Approved`.

## Mission & Product Vision

- **Vision:** **"Copilot for Options Decisions"**, not *"AI Guru for Options Picks"*. It is the explainability layer for retail options traders — surfacing probability, risk, historical outcomes, and portfolio impact **before** they trade.
- **Hard positioning rule:** **Analytics and education only.** The product must never:
  - issue buy / sell / hold recommendations,
  - provide price targets,
  - use language such as `"guaranteed"` or `"you should"`, or
  - personalize trade recommendations.
  - *Clarification:* Personalized **analytics** on a user's own positions are allowed when the active market profile enables them; personalized **recommendations** are never allowed.
- **Launch market:** United States (`us`). Canada (`ca`) and India (`in`) follow later strictly through configuration and market adapters, with **no core code changes** (see [ADR-001](adr/ADR-001-market-agnostic-core.md)).
- **Planned pricing tiers (post-MVP):** Free $0 (5 analyses/day) · Pro $29 · Power $99 · Professional $299.

## MVP Scope (90 Days)

- **Success metric (90 days):** 50–100 active users and a paid-conversion test within 90 days.

1. **Historical Similarity Engine (`M01` — first product module, built after `M00-platform`):** Point-in-time historical setup matching (delta, IV Rank, DTE, trend regime, moneyness, earnings proximity), walk-forward outcome distributions (sample size and date range always shown, minimum-sample threshold enforced, every statistic labeled historical, not a prediction), risk factor attribution, and educational side-by-side structure comparison.
2. **Option Analyzer:** Greeks plus a transparent 0–100 **Contract Liquidity & Pricing Profile** composite built from IV Rank, moneyness, liquidity, bid-ask spread, open interest, and volume, with every component exposed (describes tradability/cost, not trade attractiveness).
3. **Strategy Comparison:** Educational side-by-side comparison of option structures (e.g., long call vs. bull call spread comparing theta, vega, and max loss). Includes conditional scenario analysis (*"IF the underlying reaches target T within H days or hits stop S..."*) clearly labeled as conditional on the move, never as a win rate or probability.
4. **Portfolio Exposure Analytics:** Portfolio-level Greeks and concentration exposure (can be toggled off per market via compliance profile).
5. **Chat Explanations:** Plain-language explanations of deterministic attribution (e.g., *"why is my call losing money"* → IV / theta / vega attribution).

### Explicit Non-Goals

- Broker integration
- Order execution
- Autotrading
- Arbitrage
- Portfolio management
- Buy/sell alerts
- Signal selling

## Architecture Overview

- **Market-agnostic core (Ports & Adapters):** All pricing, Greeks, IV solving, IV Rank/Percentile, liquidity/quality scoring, historical similarity, strategy comparison, portfolio exposure, agents, and the compliance guardrail engine live in a shared, market-agnostic core operating strictly on a canonical internal data model. Adding a market requires only a market profile YAML (`agentkit/project/config/markets/<code>.yaml`) and a `MarketDataAdapter` implementation.
- **Proposed stack (to be confirmed in planned `ADR-002`):**
  - Backend / analytics & quant services: **Python 3.12 + FastAPI** (`py_vollib` (European) + American pricing library per `ADR-002`, `pandas`, `numpy`)
  - Similarity store & relational database: **PostgreSQL + pgvector**
  - Frontend: **Angular** using the AgentKit Dashboard Shell pack (`agentkit/project/config/ui-shell.json`, enabled)
  - Messaging: **None** for MVP (no Kafka / transactional outbox)
- **Multi-tenancy decision:** One auto-created personal tenant per user for MVP (`CR-TENANT-001` and `CR-RAG-001` remain enabled). Organization / white-label multi-tenancy is deferred to production.
- **Agents & platform decision:** Build **`M00-platform`** before `M01-historical-similarity`. `M00-platform` includes **only**: market profile loader, canonical data model, `MarketDataAdapter` port + `us` adapter, pricing/Greeks/IV engine, the **Compliance** agent (final reviewer; no AI-generated output reaches the user unreviewed), and agent orchestration plumbing. The **Historical** agent ships with `M01`; **Market**, **Volatility**, **Portfolio**, and **Education** agents ship with the modules that need them (`M02+`). Deterministic engines calculate; AI explains — the LLM never computes numbers (`CR-AI-001`).
- **Legacy reference prototypes:** `legacy/copi.py` and `legacy/simulated_trades.py` are **read-only reference files**, never imported into production code. Reuse decisions and known bugs will be recorded in planned `ADR-004`.
- Architecture docs: `agentkit/project/architecture/`
- Architecture Decision Records:
  - [ADR-001: Market-Agnostic Core with Configurable Market Adapters](adr/ADR-001-market-agnostic-core.md) — `Accepted`
  - `ADR-002`: Proposed Stack, American Pricing Implementation & Core Standard Overrides (Python/FastAPI vs. Java/Spring defaults; `QuantLib` vs. binomial/Bjerksund-Stensland & dividend inputs) — *Planned*
  - `ADR-003`: US MVP Market Data Vendor Selection (Polygon vs. Tradier vs. Databento) — *Planned*
  - `ADR-004`: Legacy Prototype Reuse & Known Issues (`copi.py`, `simulated_trades.py`) — *Planned*

## Security & Compliance Invariants

- **No hardcoded secrets, keys, tokens, or credentials** (`CR-SEC-002`).
- **Deterministic authority (`CR-AI-001`):** Deterministic domain engines compute all numbers (Greeks, IV, scores, win rates, drawdowns, P&L). LLMs only explain structured deterministic outputs and never calculate figures or bypass compliance checks.
- **Mandatory Compliance gate:** Every user-facing explanation/output passes through the shared Compliance guardrail engine configured with the active market's `compliance_profile` (banned phrases, disclaimer text, allowed features).
- **Legal wording status:** All market-specific disclaimer and compliance text is placeholder until reviewed and confirmed with counsel (marked `TODO-legal`).
- **Market access gating:** Access to market data, analytics, and endpoints is strictly gated to markets marked `enabled: true` in their market profile config.
- **Vendor display & redistribution licensing:** All market data display, caching, retention, and redistribution must respect the active data vendor's licensing terms.
- **Personal data protection:** Uploaded portfolios and trade journals are treated as tenant-isolated, encrypted, user-deletable personal data (`CR-TENANT-001`).
- **Data delay enforcement:** Market-level `data_delay_policy` is enforced by config (e.g., India `in` requires a minimum 30-day data lag for any education-mode display).
- **No look-ahead bias / reproducibility:** Historical similarity and backtest computations must use point-in-time data only, handle survivorship, seed randomness, and version feature definitions.
- **Spec-Driven Development hard gate (`CR-SDD-001`):** No production code is written until `requirements.md`, `design.md`, and `tasks.md` for the module all have `status: Approved` (human-only).

## Current Development Priority

- **Current phase:** Project kickoff & architecture foundation (Step 0/1 complete; awaiting human review of `BASELINE.md`, `project.yaml`, and `ADR-001`).
- **Ordered next steps (pending approval):**
  1. Approve `ADR-001` (`status: Accepted`) and review `project.yaml`; keep `BASELINE.md` `locked: false` until `M00-platform` specs are approved.
  2. Complete planned kickoff ADRs (`ADR-002`, `ADR-003`, `ADR-004`).
  3. Specify and build **`M00-platform`** (market profile loader, canonical data model, `MarketDataAdapter` port + `us` adapter, pricing/Greeks/IV engine, Compliance agent, and agent orchestration plumbing) via `/spec-new` → `/spec-design` → `/spec-tasks` (stopping for human approval at each gate). Once `M00-platform` specs are approved, lock `BASELINE.md`.
  4. Specify and build **`M01-historical-similarity`** (including the Historical agent) via `/spec-new` → `/spec-design` → `/spec-tasks`.
  5. Subsequent MVP modules (`M02+`): Option Analyzer, Strategy Comparison (including conditional scenario analysis), Portfolio Exposure Analytics, and Chat Explanations (shipping the Market, Volatility, Portfolio, and Education agents with the modules that need them).
