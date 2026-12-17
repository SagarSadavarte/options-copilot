---
id: ADR-001
title: Market-Agnostic Core with Configurable Market Adapters
status: Accepted # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [DDD Architect, Backend Engineer, Data Engineer, Security Engineer]
informed: [Product Owner, Frontend Engineer, QA Engineer]
---
# ADR-001: Market-Agnostic Core with Configurable Market Adapters

## Context and Problem Statement

`options-copilot` is launching in the US options market (`us`), with Canada (`ca`) and India (`in`) planned as subsequent markets. Options markets differ in exercise style (American vs. European), contract multipliers/lot sizes, expiry schedules, currencies, timezones, trading calendars, risk-free rate sources, data vendors, data-delay regulations (e.g., India's education-mode lag), and compliance rules. We must decide how to structure the codebase so adding a new market does not duplicate quantitative logic or pollute the core domain with market-specific conditionals.

## Decision Drivers

- **Maximum reuse of quant & compliance logic:** Pricing, Greeks, IV solving, similarity matching, strategy comparison, portfolio exposure, agents, and compliance enforcement are mathematically and structurally shared across markets.
- **Zero core edits per new market:** Adding `ca`, `in`, or any future market must require only a configuration file and a market adapter implementation.
- **Vendor and exchange isolation:** Vendor quirks and exchange-specific column formats (e.g., NSE F&O bhavcopy `CE`/`PE`, Polygon vs. Tradier vs. Databento payloads) must never leak into domain code.
- **Strict per-market regulatory compliance:** Disclaimers, banned phrases, allowed features (e.g., toggling portfolio analytics off in a given jurisdiction), and minimum data-delay policies must be enforced declaratively per market.
- **MVP delivery speed:** Keep the architecture simple (modular monolith with ports & adapters) without prematurely splitting into per-market microservices.

## Considered Options

1. **Option 1:** Market-agnostic core + canonical data model + `MarketDataAdapter` port + per-market YAML profiles (Ports & Adapters / Hexagonal Architecture).
2. **Option 2:** Separate backend services/repositories per market (`options-us`, `options-ca`, `options-in`).
3. **Option 3:** Single codebase with inline `if market == "us"` / `elif market == "in"` branching throughout domain and API layers.

## Decision Outcome

**Chosen option:** **Option 1 — Market-agnostic core + canonical data model + `MarketDataAdapter` port + per-market YAML profiles**, because it delivers maximum code reuse, enforces vendor/exchange isolation, supports declarative per-market compliance, and lets us prove zero-core-edit extensibility via an automated architecture test while keeping MVP operations simple.

### 1. Shared Core (Market-Agnostic)

The following components reside inside the shared core and contain **no** market codes, vendor SDKs, or exchange-specific parsing:

- **Pricing & Greeks engine:** Black-Scholes for European exercise; binomial / Bjerksund-Stensland (or `QuantLib`) for American exercise — selected purely by the `exercise_style` configuration flag from the market profile.
  - *Note:* `py_vollib` is **Black-Scholes (European) only**, whereas US equity options are **American**. Planned `ADR-002` must explicitly select and specify the American pricing implementation (`QuantLib` or a tested binomial / Bjerksund-Stensland implementation) and dividend inputs.
- **IV solver**
- **IV Rank / Percentile calculator**
- **Contract Liquidity & Pricing Profile** (transparent 0–100 composite with all component scores exposed; describes tradability/cost, not trade attractiveness)
- **Historical Similarity Engine** (versioned feature vector + walk-forward outcome labeling)
- **Strategy comparison** (side-by-side educational comparison and conditional scenario analysis)
- **Portfolio exposure analytics** (Greeks and concentration)
- **Agents** (Market, Volatility, Historical, Portfolio, Education)
- **Compliance guardrail engine** (shared enforcement logic; only the rule set varies by market profile)

### 2. Canonical Data Model

The core operates exclusively on one internal canonical schema for:

- **Underlyings** (canonical identifier, market code, currency, instrument class, status/survivorship metadata)
- **Option contracts** (contract identifier, underlying, option type `call`/`put`, strike, expiry date, exercise style, contract multiplier / lot size)
- **Chain snapshots** (as-of timestamp, price/close/mark, bid, ask, volume, open interest, underlying price, data-delay metadata)
- **Corporate actions** (splits, mergers/delistings, symbol changes, and contract adjustments for point-in-time adjustments and survivorship handling)
- **Corporate events** (earnings dates, ex-dividend dates)
- **Dividends** (historical and announced cash/special dividend amounts, currencies, and dates)

Every `MarketDataAdapter` maps its external vendor or exchange format into this canonical schema at the adapter boundary. The core never sees vendor or exchange formats.

### 3. Market Adapter Interface (Port)

All market data access flows through a single `MarketDataAdapter` port interface exposing:

- `get_chain(...)`
- `get_history(...)` — must return **point-in-time** chain snapshots strictly as known on the `as_of` date (no restated or backfilled values)
- `get_underlying_history(...)`
- `get_calendar(...)`
- `get_risk_free_curve(...)`
- `get_corporate_events(...)`
- `get_corporate_actions(...)`

*(Exact method signatures, parameter types, and return DTOs will be specified in module `design.md` specs under `CR-API-001`.)*

Initial implementations:

- **`us` (active for MVP):** US equity/index options adapter backed by one of Polygon, Tradier, or Databento (vendor selection and justification to be recorded in planned `ADR-003`).
- **`ca` (stub):** Montréal Exchange / TMX adapter stub (disabled via config).
- **`in` (stub):** NSE F&O bhavcopy adapter stub (disabled via config; NSE column parsing from `legacy/copi.py` will be ported here, never into the shared core).

### 4. Market Profile Configuration

Each market is declared in `agentkit/project/config/markets/<code>.yaml` (`us.yaml` active; `ca.yaml` and `in.yaml` present with `enabled: false`). Required fields:

- `enabled` (`true` / `false`)
- `exercise_style` (per instrument class, e.g., equity vs. index)
- `settlement_type` (`cash` | `physical`) and `settlement_timing` (`AM` | `PM`) per instrument class
- `contract_multiplier` / lot size source
- `currency`, `timezone`, `trading_calendar`
- `expiry_schedule`
- `risk_free_rate_source` (e.g., US Treasury / CA T-bill / IN T-bill)
- `dividend_handling`
- `data_vendor` + `data_delay_policy` (e.g., `in` requires a minimum 30-day data lag for any education-mode display)
- `compliance_profile` (disclaimer text, banned phrases, allowed features per market — e.g., portfolio analytics can be disabled per market; all legal wording marked `TODO-legal` until confirmed with counsel)
- `ticker_format`

### 5. Compliance Profiles per Market

The Compliance guardrail engine is shared across all markets; only its input `compliance_profile` varies. Every user-facing explanation/output is checked against the active market's profile before delivery.

### Consequences

- **Good:** Adding a new market is bounded to adding one YAML file and one adapter, plus registering the adapter — zero changes to pricing, similarity, or compliance engines.
- **Good:** Market-specific regulations (such as data-delay lags or disabled features) are auditable in versioned YAML rather than buried in application code.
- **Good:** Prototype bugs and NSE-specific logic stay cleanly quarantined in the `in` adapter and `legacy/`.
- **Good:** Deterministic unit tests for the core can run with an in-memory stub adapter and synthetic market YAML without touching external vendors.
- **Bad / Trade-off:** Upfront design discipline is required to keep the canonical schema expressive enough for diverse markets (e.g., varying lot sizes in India vs. fixed 100 in US, index vs. equity exercise styles).
- **Bad / Trade-off:** Unusual future market mechanics (e.g., exotic settlement rules) may occasionally require extending the canonical schema or adding a config flag.
- **Mitigation:** Start with the minimal canonical fields needed for `us`, validate the schema against `ca` and `in` profiles (including `legacy/copi.py` fields), and enforce boundary isolation automatically in CI.

### Confirmation

- **Architecture fitness test (mandatory):** Ship an automated test proving that a brand-new synthetic market (e.g., `xx`) can be registered and exercised by adding only a `xx.yaml` profile and an in-memory `MarketDataAdapter` implementation, with **zero edits** to the shared core.
- **Dependency boundary check:** Automated import/dependency check verifying the shared core module never imports from adapter packages, vendor SDKs, or `legacy/`.
- **Config schema validation:** Validate `agentkit/project/config/markets/*.yaml` against a strict schema in CI (including checking `enabled` flags, required fields, and `data_delay_policy`).
- **Compliance tests:** Verify the shared Compliance guardrail applies different `compliance_profile` rule sets per market (banned phrases, disclaimers, and feature gating).

## Pros and Cons of the Options

### Option 1: Market-Agnostic Core + Ports & Adapters + YAML Profiles
- **Good:** Enforces clean separation of concerns; single source of truth for quant math and compliance; easy to test deterministically.
- **Neutral:** Requires a small adapter registry and YAML schema loader at startup.
- **Bad:** Slight initial indirection when onboarding only one market (`us`).

### Option 2: Separate Services/Repositories per Market
- **Good:** Independent deployment and scaling per jurisdiction.
- **Neutral:** Clear physical boundary between markets.
- **Bad:** Heavy duplication of quant engines, similarity logic, and compliance guardrails; excessive operational overhead for an MVP.

### Option 3: Inline `if market == ...` Branching in Core
- **Good:** Fastest to hack together for a single prototype.
- **Neutral:** Single deployable unit.
- **Bad:** High risk of regression across markets, leaks vendor/exchange formats into quant code, hard to audit regulatory compliance, and directly violates the project's core architecture requirement.

## More Information

- Related baseline: [BASELINE.md](../BASELINE.md)
- Related rules: `CR-DDD-001` ([rule-ddd-discipline.md](../../core/rules/rule-ddd-discipline.md)), `CR-AI-001` ([rule-ai-boundaries.md](../../core/rules/rule-ai-boundaries.md)), `CR-API-001` ([rule-api-first.md](../../core/rules/rule-api-first.md))
- Related planned ADRs:
  - `ADR-002`: Proposed Stack, American Pricing Implementation & Core Standard Overrides (Python/FastAPI vs. Java/Spring defaults; `QuantLib` vs. binomial/Bjerksund-Stensland & dividend inputs)
  - `ADR-003`: US MVP Market Data Vendor Selection (Polygon vs. Tradier vs. Databento)
  - `ADR-004`: Legacy Prototype Reuse & Known Issues (`copi.py`, `simulated_trades.py`)
- Related future module specs: `M00-platform`, `M01-historical-similarity` (to be created under `agentkit/project/specifications/` after kickoff review)
