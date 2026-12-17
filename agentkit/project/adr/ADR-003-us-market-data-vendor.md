---
id: ADR-003
title: US Market Data Integration Pattern (First Release)
status: Proposed # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [Data Engineer, Backend Engineer, Security Engineer, Product Owner]
informed: [Frontend Engineer, QA Engineer]
---
# ADR-003: US Market Data Integration Pattern (First Release)

## Context and Problem Statement

The `us` market is the launch market for `options-copilot`, and `M01-historical-similarity` requires **point-in-time historical option chains** (bid, ask, volume, open interest, underlying price) with **survivorship-bias-free coverage** (expired contracts and delisted underlyings), **corporate actions**, and **earnings dates**. Meanwhile, the daily user experience requires **legally licensed in-app display and derived analytics** for paying and free retail (non-professional) users — and potentially professional users later — without violating OPRA redistribution terms. This ADR decides the **integration pattern and gating rules** for the **first release** (`M00–M05`); the **named vendor contract selection** is tracked separately in [ADR-008](ADR-008-us-vendor-contract.md) so this pattern decision can be accepted independently of vendor quotes.

## Decision Drivers

- **Point-in-time completeness & multi-regime depth:** Historical chains must include bid/ask, volume, and open interest strictly as known on `as_of` date, spanning multiple volatility regimes (not truncated to a single shallow window).
- **Survivorship handling:** Must cover both expired option contracts and **delisted underlying symbols**.
- **Single-vendor vs. split-vendor flexibility:** No single low-cost vendor necessarily excels at all three of (a) deep historical options + OI, (b) earnings dates & corporate actions, and (c) affordable delayed/EOD daily commercial display.
- **Licensing compliance before ingest:** External in-app display and derived analytics for paying users require written vendor/exchange permission — never a personal-use-only brokerage feed.
- **Pre-trade latency fit:** `M00–M05` is a pre-trade analytics and education product, not an execution platform; real-time OPRA tick streaming is unnecessary for the first release.

## Considered Options

1. **Option 1 (Chosen):** **Split-vendor facade behind `UsMarketDataAdapter`**, using **EOD / 15-minute delayed data** for the first release, with **Tradier rejected** and a **mandatory written licensing gate** before any production ingest. (If a single signed vendor later satisfies all criteria in [ADR-008](ADR-008-us-vendor-contract.md), the facade simply delegates all methods to that one client.)
2. **Option 2:** Require a single monolithic vendor for both historical backfill, earnings/corporate actions, and live/daily chains.
3. **Option 3:** Use a retail broker-dealer API (Tradier) for US market data in the first release.
4. **Option 4:** Stream real-time OPRA tick data for the first release.

## Decision Outcome

**Chosen option:** **Option 1 — Split-vendor facade behind `UsMarketDataAdapter`, EOD / 15-minute delayed for the first release, Tradier rejected, mandatory licensing gate before ingest.**

### 1. Binding Pattern Rules
1. **Split-vendor facade:** `UsMarketDataAdapter` implements the single `MarketDataAdapter` port ([ADR-001](ADR-001-market-agnostic-core.md)) and may delegate to distinct upstream providers for:
   - historical option chain backfill (`get_history`),
   - daily / current delayed chain (`get_chain`),
   - underlying history & corporate actions (`get_underlying_history`, `get_corporate_actions`), and
   - corporate events / earnings dates (`get_corporate_events`).
   The shared core never knows how many upstream vendors back `us`.
2. **EOD / 15-minute delayed for first release:** The first release serves **EOD or >= 15-minute delayed** snapshots (not live OPRA streaming), drastically reducing first-release OPRA display fees and real-time redistribution complexity. Real-time streaming is a future upgrade behind the same adapter.
3. **Deterministic recomputation:** Even if a vendor supplies precomputed IV or Greeks, `options-copilot` **must** recompute IV and Greeks using our own deterministic `PricingEngine` ([ADR-002](ADR-002-stack-pricing-and-standard-overrides.md)) so numbers remain transparent, auditable, and consistent across markets.
4. **Canonical normalization at the boundary:** All option contracts are normalized immediately to standard OCC 21-character symbols (or canonical `(underlying_id, expiry, option_type, strike)`) inside the adapter sub-clients, stripping vendor prefixes (such as `O:`).
5. **Tradier rejected:** Tradier is formally rejected for the US adapter because it lacks historical options chains / expired contracts and is a broker-dealer utility tied to individual brokerage accounts (incompatible with standalone multi-user SaaS redistribution and our non-goal of broker integration).
6. **Mandatory licensing gate before production ingest:** **No production data ingestion or external user display may begin** until [ADR-008](ADR-008-us-vendor-contract.md) is `Accepted` with written vendor confirmation covering quotes, in-app display, derived analytics for paying users, non-pro vs. pro declarations, and required attribution strings (`TODO-legal`).

### Consequences

- **Good:** Decouples `M00-platform` architecture and adapter-port design from vendor sales/quoting cycles.
- **Good:** Allows pairing best-of-breed historical depth with an affordable commercial delayed/EOD daily feed — or collapsing to one vendor with zero core edits.
- **Good:** Eliminates unlicensed personal-use feeds (Tradier) and unnecessary live OPRA fees in the first release.
- **Bad / Trade-off:** Splitting vendors requires OCC symbol reconciliation and underlying identifier mapping (especially across ticker changes and delistings) inside `UsMarketDataAdapter`.
- **Mitigation:** Enforce canonical OCC symbol normalization and point-in-time underlying ID mapping in `M00-platform` integration tests using recorded fixtures.

### Confirmation

- `us.yaml` sets `data_delay_policy.mode: delayed` (`min_delay_minutes: 15`) or `eod` and `data_vendor.status: pending_signup_verification` until [ADR-008](ADR-008-us-vendor-contract.md) is accepted.
- `M00-platform` `UsMarketDataAdapter` unit/integration tests run strictly against recorded fixtures (no live vendor calls in CI).
- Production ingest pipeline checks/gates on signed vendor contract acceptance in [ADR-008](ADR-008-us-vendor-contract.md).

## Pros and Cons of the Options

### Option 1: Split-Vendor Facade + EOD/15-Min Delayed + Licensing Gate
- **Good:** Unblocks architecture now; avoids shallow OI history traps; keeps first-release OPRA licensing manageable; zero core impact if vendors change.
- **Neutral:** Named vendor selection is cleanly deferred to [ADR-008](ADR-008-us-vendor-contract.md).
- **Bad:** Requires reconciliation across up to two/three upstream feeds if split.

### Option 2: Single Monolithic Vendor Only
- **Good:** Simpler ingestion and one contract.
- **Neutral:** None.
- **Bad:** Forces a compromise between historical depth/OI, earnings coverage, and first-release display cost.

### Option 3: Tradier *(Rejected)*
- **Good:** Simple live options chain API for personal trading.
- **Neutral:** Broker-dealer focused.
- **Bad:** **Rejected** — no historical options chains/expired contracts; personal brokerage licensing incompatible with multi-user SaaS redistribution.

### Option 4: Real-Time OPRA Streaming in First Release
- **Good:** Sub-second quotes.
- **Neutral:** None.
- **Bad:** Unnecessary for pre-trade historical analytics; triggers heavy live OPRA display fees, per-user reporting, and streaming infrastructure.

## More Information

- Related ADRs: [ADR-001](ADR-001-market-agnostic-core.md), [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md), [ADR-008](ADR-008-us-vendor-contract.md) *(named vendor contract selection)*
- Related baseline: [BASELINE.md](../BASELINE.md)
- Related market config: [us.yaml](../config/markets/us.yaml)
