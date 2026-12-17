---
id: ADR-008
title: US Vendor Contract Selection
status: Proposed # Proposed (do not accept until vendor quotes & written licensing are received) | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [Data Engineer, Backend Engineer, Security Engineer, Product Owner]
informed: [Frontend Engineer, QA Engineer]
---
# ADR-008: US Vendor Contract Selection

> [!IMPORTANT]
> **Status gate:** This ADR must remain **`Proposed`** until **written vendor quotes** and **written commercial licensing confirmation** are received and archived. Do not enable production US data ingestion until accepted (see [ADR-003](ADR-003-us-market-data-vendor.md)).

## Context and Problem Statement

[ADR-003](ADR-003-us-market-data-vendor.md) establishes the **US market data integration pattern** for the first release (`M00–M05`): a split-vendor facade behind `UsMarketDataAdapter`, EOD / 15-minute delayed data, Tradier rejected, and a mandatory licensing gate before ingest. This ADR compares the candidate **named vendors** and records the mandatory verification checks required to sign the first-release contract(s).

## Decision Drivers

- **Point-in-time historical option chains:** Bid, ask, volume, and open interest strictly as known on `as_of` date (no restated/backfilled values).
- **Multi-regime history depth:** Ideally >= 5–10+ years of clean EOD chains with OI so `M01` covers diverse volatility regimes (including 2018–2021).
- **Delisted UNDERLYING coverage:** Not just expired option contracts — must include delisted/merged underlying equities (e.g., ticker changes, acquisitions, bankruptcies) to eliminate survivorship bias.
- **Corporate actions, dividends & earnings dates:** Required for `ADR-002` discrete-dividend pricing and `M01` earnings-proximity matching.
- **Commercial licensing for paying users:** Written permission to display **derived analytics** (and any delayed/EOD quotes) to **paying users** in a multi-user SaaS web app, with clear non-professional vs. professional user rules.
- **First-release cost predictability:** Acceptable spend for the initial 50–100 active user cohort and paid-conversion test.

## Mandatory Pre-Signing Verification Checks

Before moving this ADR to `Accepted`, the following three checks (plus pricing) must be verified **in writing** with the chosen vendor(s):

- **(a) Permission to display derived analytics to paying users:** Confirm written commercial/redistribution license allowing `options-copilot` to display (1) **derived analytics** (historical similarity statistics, Greeks, IV, IV Rank, Contract Liquidity & Pricing Profile, strategy comparisons) and (2) any **EOD / 15-minute delayed quotes** (bid/ask/mark/OI/volume) to **paying SaaS users** (both non-professional and, if applicable, professional users). Confirm whether subscriber self-attestation and specific OPRA/vendor attribution text are required (`TODO-legal`).
- **(b) Delisted UNDERLYING coverage:** Confirm explicitly whether the historical dataset includes **delisted, merged, and renamed underlying equities** (not merely expired option contracts on currently active tickers), along with point-in-time symbology / identifier mapping (`TODO-verify`).
- **(c) Earnings-date source (if Databento path):** Raw OPRA does not carry earnings calendars. If Databento is selected for historical backfill, explicitly name and contract the **separate earnings-date (and dividend/corporate-action) source** with point-in-time historical earnings announcement dates (`TODO-verify`).

## Candidate Vendor Comparison Matrix

> **Verification & pricing disclaimer:** **All vendor facts below are `TODO-verify`** against official vendor documentation and contracts prior to signing. All pricing is **`verify at signup`** — no prices are invented here. *(Tradier was already rejected in [ADR-003](ADR-003-us-market-data-vendor.md).)*

| Criterion | Massive (formerly Polygon.io) | Databento (OPRA) | ORATS *(historical alt.)* | Cboe DataShop *(historical alt.)* |
|---|---|---|---|---|
| **PIT historical chains (bid/ask, vol, OI)** | Trades/quotes (tick NBBO) + OHLCV bars; historical OI reportedly starts Sep 1, 2022 on higher tiers (`TODO-verify` exact schema, EOD snapshot bundling & PIT semantics) | Tick/1s/1m `CMBP-1`/`CBBO`, `OHLCV`, `Statistics`, `Definitions` (`TODO-verify` EOD OI availability in OPRA statistics schema & PIT semantics) | Cleaned EOD snapshots & 1-min intraday with bid/ask, vol, OI + proprietary SMV/Greeks (`TODO-verify` exact PIT semantics; we still recompute Greeks per ADR-002) | Raw OPRA trades, quotes, EOD summaries (`TODO-verify` OI inclusion & Greeks add-on) |
| **History depth** | Multi-year bars/quotes; OI reportedly since 2022-09-01 (`TODO-verify` exact start by tier) | Reportedly since 2013-04-01 (`TODO-verify` exact start for every schema needed) | Reportedly since 2007 (EOD) / 2020-08 (1-min) (`TODO-verify` exact start & completeness) | Multi-year OPRA archive (`TODO-verify` exact start date) |
| **Corporate actions & dividends** | Equity corporate actions & dividends endpoints (`TODO-verify` PIT `as_of` & adjustment semantics) | Primarily raw market data / instrument definitions (`TODO-verify` corporate actions & dividends coverage) | Splits, mergers, dividends reportedly integrated (`TODO-verify` exact coverage & PIT semantics) | Dedicated exchange corporate action reports (`TODO-verify` full-market coverage beyond Cboe BZX) |
| **Earnings dates** | `TODO-verify` (check Massive native financials/earnings or Benzinga add-on) | **No** — raw OPRA has no earnings calendar (**requires Check (c)** separate source; `TODO-verify`) | Reportedly native historical & upcoming earnings dates + implied/actual moves (`TODO-verify` PIT announcement dates & BMO/AMC timing) | **No** — typically requires separate LiveVol / secondary feed (`TODO-verify`) |
| **Delisted UNDERLYING coverage (Check b)** | `TODO-verify` (reportedly retains expired option contracts & `as_of` contract queries; confirm **delisted underlying equities** & symbology) | `TODO-verify` (OPRA covers expired contracts; confirm **delisted underlying equity** history & symbol mapping) | `TODO-verify` (confirm explicit **delisted underlying equity** inclusion in EOD archive) | `TODO-verify` (confirm **delisted underlying** mapping in historical archive) |
| **Licensing: derived analytics & display to paying users (Check a)** | `TODO-legal` / `TODO-verify` — standard developer plans are typically non-display/personal; verify commercial/business tier for external **paying** user display + OPRA rules | `TODO-legal` / `TODO-verify` — licensed OPRA Vendor of Record; verify T+1 historical vs. delayed/live display & derived-analytics redistribution to **paying** users (Non-Pro vs. Pro) | `TODO-legal` / `TODO-verify` — confirm enterprise/redistribution tier permitting **paying** SaaS users to view derived analytics & delayed/EOD quotes | `TODO-legal` / `TODO-verify` — strict external redistribution rules; verify enterprise licensing for derived works shared with **paying** users |
| **Real-time vs. delayed** | Delayed (15-min) & real-time tiers (`TODO-verify`) | Historical (T+1) pay-as-you-go; live/intraday via subscription (`TODO-verify`) | Delayed / near-EOD & intraday API (`TODO-verify`) | Historical / EOD batch delivery (`TODO-verify`) |
| **Cost at first-release scale** | **Verify at signup** (Options vs. Business/Display tier) | **Verify at signup** (usage-based per-GB historical; subscription for live) | **Verify at signup** (historical archive + tiered/enterprise API) | **Verify at signup** (a-la-carte per symbol/date/schema + enterprise licensing) |

## Considered Shortlist Paths

1. **Path 1 (Primary shortlist — ORATS + optional Massive):** ORATS for deep EOD historical backfill (bid/ask/vol/OI/dividends/earnings) + daily EOD/delayed chains if one commercial redistribution contract covers both; otherwise pair with Massive (Polygon) for daily delayed snapshots and corporate actions.
2. **Path 2 (Databento + daily/events vendor):** Databento OPRA for raw historical backfill (pay-as-you-go) + Massive (Polygon) for daily delayed snapshots + a **named earnings-date source (Check c)** and verified dividend/delisted-underlying coverage.
3. **Path 3 (Massive only):** Single-vendor simplicity, *only if* OI history starting ~Sep 2022 is explicitly accepted as sufficient depth (misses 2018–2021 volatility regimes) and Checks (a) & (b) + earnings are satisfied.

## Decision Outcome

**Pending (`Proposed`).** No named vendor is locked until quotes and written responses to Checks **(a)**, **(b)**, and **(c)** are collected. Once selected, fill in the chosen vendor(s), signed license summary, and exact OPRA/vendor attribution text here, move `status` to `Accepted`, and update [us.yaml](../config/markets/us.yaml) (`data_vendor.status: active`).

### Consequences

- **Good:** Prevents signing an unlicensed or survivorship-biased feed before verifying the three highest-risk gaps.
- **Good:** Keeps all first-release facts cleanly marked `TODO-verify` and pricing `verify at signup`.
- **Bad / Trade-off:** Production US ingest is blocked until vendor onboarding and written licensing complete.
- **Mitigation:** Start vendor outreach in parallel with `M00-platform` spec work; build `UsMarketDataAdapter` against canonical fixtures first.

### Confirmation

- Written vendor quotes and license addenda archived (covering Checks a, b, c).
- `us.yaml` updated with signed vendor names, attribution string (`TODO-legal` resolved), and `data_vendor.status: active`.
- This ADR's `status` updated to `Accepted` by a human decision maker.

## More Information

- Related ADRs: [ADR-001](ADR-001-market-agnostic-core.md), [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md), [ADR-003](ADR-003-us-market-data-vendor.md) *(integration pattern)*
- Related baseline: [BASELINE.md](../BASELINE.md)
- Related market config: [us.yaml](../config/markets/us.yaml)
