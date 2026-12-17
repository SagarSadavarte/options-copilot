---
id: ADR-004
title: Legacy Prototype Reuse and Known-Issues Disposition
status: Proposed # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [Backend Engineer, Data Engineer, QA Engineer, Product Owner]
informed: [Frontend Engineer, Security Engineer]
---
# ADR-004: Legacy Prototype Reuse and Known-Issues Disposition

## Context and Problem Statement

Two legacy Python prototype scripts have been preserved under `legacy/` as **read-only reference material**: `legacy/copi.py` (India NSE F&O bhavcopy preprocessing, IV solve, and Greeks) and `legacy/simulated_trades.py` (India NSE stock walk-forward trade simulation, bucketed sampling, and strategy dictionary). Neither script is production-ready: both target Indian NSE data (`CE`/`PE`, `.NS`), run side-effecting downloads at import time, have no tests, and contain quantitative and compliance-sensitive bugs. We must explicitly record **what concepts are reused**, **what is discarded or restricted**, and **where each known bug is fixed** (shared core vs. `in` adapter).

## Decision Drivers

- **Zero import of legacy code:** Production code (`backend/`, `frontend/`, `contracts/`, `infra/`) must never import from `legacy/`.
- **Clean market separation (`ADR-001`):** NSE-specific parsing stays strictly inside the `in` adapter (stubbed/disabled for MVP); reusable quant concepts live in the market-agnostic shared core.
- **Statistical honesty & compliance:** Sampled success rates must never be misrepresented as unconditional win rates or probabilities; strategy comparisons must never emit a single "optimal pick".
- **Traceability:** Every known bug in both prototypes must have a named owner/location (`core` vs. `in` adapter) so none are accidentally ported forward.

## Considered Options

1. **Option 1 (Chosen):** Keep `legacy/` strictly read-only; **re-implement** approved concepts cleanly using TDD in the shared core and `in` adapter while explicitly fixing every known bug.
2. **Option 2:** Refactor `legacy/copi.py` and `legacy/simulated_trades.py` in place and import them directly into `backend/`.
3. **Option 3:** Discard both prototypes completely without capturing their reuse/bug lessons.

## Decision Outcome

**Chosen option:** **Option 1 — Read-only `legacy/` reference + clean TDD re-implementation** with an explicit reuse/restriction matrix and bug-disposition table below.

### 1. What We Reuse (Concepts & Algorithms — Re-implemented, Not Imported)

| Source | Reused Concept | Target Module / Layer | Notes |
|---|---|---|---|
| `legacy/copi.py` | **Canonical column normalization** (mapping raw exchange fields to standard `timestamp`, `symbol`, `expiry_date`, `strike`, `option_type`, `close`, `open_interest`, `volume`, `underlying`, `lot_size`) | Shared core canonical schema (`M00`) + `in` adapter mapping (future) | Use canonical `call`/`put` internally (not `CE`/`PE` or `c`/`p`). |
| `legacy/copi.py` | **Intrinsic-value floor / arbitrage check** before IV solve | Shared core `PricingEngine` (`M00`) | Do **not** silently mutate `close` to `intrinsic + 0.05` as a fake market price; instead validate `price >= intrinsic` (discounted for European / raw for American) and flag/reject below-intrinsic quotes with an explicit status code. |
| `legacy/copi.py` | **Nearest-strike selection** helper (filtering chain to N nearest strikes around spot) | Shared core chain utilities (`M00`/`M01`) | Useful for display/candidate reduction; **never** used to identify a contract across dates (see strike re-ranking bug below). |
| `legacy/copi.py` | **IV & Greeks computation workflow** | Shared core `PricingEngine` (`M00`) | European via `py_vollib`; American via `QuantLib` per `ADR-002`. |
| `legacy/simulated_trades.py` | **Walk-forward stop/target labeling (`_simulate`)** with **conservative stop-first rule** on a same-day touch (`low <= stop` and `high >= target` → `Loss`) | Shared core `HistoricalSimilarityEngine` (`M01`) | Used for **ALL unsampled** walk-forward outcomes to compute unconditional historical win rates, median/avg gain, avg loss, worst drawdown, and median hold days. Also handle "neither hit within horizon" explicitly (expired/timeout outcome, not silently dropped without reporting count). |
| `legacy/simulated_trades.py` | **Strategy-leg notation concept** (compact declarative representation of multi-leg option structures) | Shared core `StrategyComparison` (`M03`) | Re-implement as strongly typed dataclasses/enums referencing **locked contract keys** (strike + expiry + option type + side + ratio), **not** bare daily rank tuples. |

### 2. Restricted / Compliance-Controlled Reuse

- **Bucketed sampled `success_rate` (`generate_trades`):** Because `simulated_trades.py` **samples** winners and losers to hit a chosen `success_rate` (0.5 / 0.6 / 0.7), a hit rate is **never** a statistical finding.
  - **Allowed use (`M03` only — conditional scenario analysis):**
    - Report strategy outcomes **separately** for **target-hit** cases (*"IF the underlying hits target T within H days"*) vs. **stop-hit** cases (*"IF the underlying hits stop S within H days"*), with sample sizes and date ranges for each.
    - Any **blended view** combining target-hit and stop-hit outcomes **must** use a **user-entered** hit rate, explicitly labeled as **the user's assumption**.
    - **The system never chooses, defaults-as-truth, or displays a hit rate as a finding or probability.**
  - **Forbidden use:** Must never be used for `M01` unconditional historical win rates (which come strictly from all unsampled walk-forward outcomes).
- **"Optimal strategy per bucket" (step 6 in `simulated_trades.py` comments):**
  - **Allowed use (`M03`):** **Ranked side-by-side comparison** with **sample sizes, date ranges, and risk metrics** (never phrased as "do this" or a single "best/optimal pick"). Must pass through the Compliance agent.

### 3. Known Bugs & Where Each Gets Fixed

| # | File | Known Bug / Issue | Fix Location | Required Fix |
|---|---|---|---|---|
| 1 | `copi.py:56,63-66` | Risk-free rate hardcoded to `0` | **Shared core** (`M00`) | Fetch point-in-time risk-free rate from `MarketDataAdapter.get_risk_free_curve(as_of)` matching time to expiry. |
| 2 | `copi.py:50` | Time to expiry `t` uses calendar days / 365 with a `1/365` floor (and ordinal dates) | **Shared core** (`M00`) | Use timezone-aware timestamps / exchange-calendar day-count convention (e.g., ACT/365F or ACT/252 configurable per market/model) with explicit handling of `0DTE` / intraday expiry instead of clamping to `1/365`. |
| 3 | `copi.py:57` | IV zeros are `replace(0, np.nan).ffill().bfill()` **across different contracts/strikes/expiries** | **Shared core** (`M00`) | **Never** forward/backward-fill IV across contracts (or dates). Mark failed/zero IV as `null` with `iv_status = INVALID` and reason code. |
| 4 | `copi.py:51-52` | Mutates `close` to `intrinsic + 0.05` when below intrinsic | **Shared core** (`M00`) | Preserve raw quote; mark below-intrinsic quote as arbitrage-violating / invalid for IV solve rather than fabricating a `+0.05` price. |
| 5 | `copi.py:20-45` | Hardcoded NSE bhavcopy columns, `CE`/`PE`, and `RELIANCE`/`NIFTY`/`BANKNIFTY` nearest-2 expiry logic | **`in` adapter** (future, disabled) | Move all NSE bhavcopy parsing and `CE`/`PE` mapping into `InMarketDataAdapter` mapping into the canonical schema; remove hardcoded symbol filters. |
| 6 | `copi.py:108` | Depends on missing external script `eod_bhav.py` via `subprocess.run` | **`in` adapter** (future, disabled) | Replace with an in-process, testable `InMarketDataAdapter` loader (or configured data vendor/bhavcopy fetcher) using injected HTTP/storage clients. |
| 7 | `copi.py:1-128` | Script-style execution at import time (downloads `^NSEI`, writes `td.json`, runs loop, writes parquet); duplicate imports; no tests | **Shared core** & **`in` adapter** | Modular functions/classes with zero side effects at import time; full TDD test suite. |
| 8 | `simulated_trades.py:208,213` | `'jade_lizzard'` legs `('b-1', 's-2', 's-2', 'b-3')` are actually a **long call/put butterfly** (a real jade lizard is a **short put + short call spread**) | **Shared core** (`M03`) | Rename the `b-1/s-2/s-2/b-3` definition to `long_call_butterfly` / `long_put_butterfly` (and fix typo `lizzard` → `lizard`). Implement true `jade_lizard` separately if included in `M03`. |
| 9 | `simulated_trades.py:197-198` | `covered_call` and `covered_put` listed in comments but missing from `strategies` dict | **Shared core** (`M03`) | Add explicit `covered_call` (long underlying + short call) and `covered_put` (short underlying + short put) definitions in `M03` if in scope, supporting underlying legs alongside option legs. |
| 10 | `simulated_trades.py:207` | Typo `buull_put_spread` | **Shared core** (`M03`) | Use canonical `bull_put_spread`. |
| 11 | `simulated_trades.py:205,210` | Single-leg tuples missing trailing comma (`('b-1-c')` is a `str`, not a 1-tuple) | **Shared core** (`M03`) | Strongly typed `list[StrategyLeg]` / dataclass definitions (checked by `mypy`). |
| 12 | `simulated_trades.py:122-134` | Duplicate symbols (`ONGC`, `BAJAJ-AUTO`, `DRREDDY`, `HEROMOTOCO`, `JSWSTEEL`, `SHREECEM`) | **`in` adapter** / universe config (future) | Universes are stored in deduplicated, validated config or fetched dynamically from `MarketDataAdapter` — never hardcoded Python lists. |
| 13 | `simulated_trades.py:124` | `HDFC.NS` is no longer listed (merged into HDFC Bank) | **`in` adapter** / universe config + **Shared core** survivorship | Use point-in-time constituent/underlying history; retain delisted/merged tickers as historical records with `status = DELISTED/MERGED` and `effective_end_date` for survivorship-free backtests, never as active tickers. |
| 14 | `simulated_trades.py:133` | `^NSE` is invalid (should be `^NSEI`) | **`in` adapter** / universe config (future) | Validate tickers against `ticker_format` in `in.yaml` and adapter symbol registry. |
| 15 | `simulated_trades.py:138-188` | All work (downloading CSVs, generating trades) runs at import time with no `if __name__ == "__main__":` guard | **Shared core** (`M01`/`M03`) | Pure functions/services with explicit CLI/API entrypoints and zero import-time side effects. |
| 16 | `simulated_trades.py:49,71-72` | `generate_trades` docstring/comment says "download" from Yahoo Finance, but actually reads local `{stock_name}.csv` | **Shared core** (`M01`/`M03`) | Inject `MarketDataAdapter` / canonical DataFrame directly; keep docstrings accurate (`standard-documentation.md`). |
| 17 | `simulated_trades.py:81-83` | Default `risk_pct` uses full-series `pct_change().std()` (look-ahead bias — includes future dates) | **Shared core** (`M01`/`M03`) | Compute rolling/trailing volatility strictly from data `<= as_of` (point-in-time only). |
| 18 | `copi.py:49` & `simulated_trades.py:204-215` | Strike labels `1–5` are re-ranked daily as spot moves; overlaying by label tracks **different contracts** day to day | **Shared core** (`M01`/`M03`) | Lock the actual canonical `contract_id` (underlying + expiry + option type + strike) at **entry** and track those **exact same contracts** through exit. |
| 19 | `copi.py:100` vs `simulated_trades.py:140` | `copi.py` only covers ~200 bhavcopy days while stock data covers 2 years | **Shared core** (`M01`/`M03`) | Explicitly intersect and report the aligned `(start_date, end_date)` date range where both underlying and option chain history exist; handle missing exit quotes explicitly. |
| 20 | `simulated_trades.py:110-112` | Crashes with `KeyError` if `trades` is empty (no matching setups in bucket) | **Shared core** (`M01`/`M03`) | Handle empty result sets cleanly and enforce minimum-sample threshold (`insufficient history`). |

### Consequences

- **Good:** Preserves valuable domain intuition from the prototypes while completely eliminating 20 known bugs (including subtle look-ahead bias in `risk_pct`, cross-contract IV filling, and daily strike re-ranking).
- **Good:** `legacy/` stays untouched as an audit trail.
- **Bad / Trade-off:** Requires re-writing code from scratch rather than quick copy-paste.
- **Mitigation:** Clean re-implementation via TDD is faster and safer than debugging import-time scripts and avoids importing NSE-specific assumptions into the `us` MVP.

### Confirmation

- `import-linter` rule (per `ADR-002`) asserts zero imports from `legacy` anywhere in `backend/`.
- `M01` `/spec-verify` includes: walk-forward stop-first labeling unit tests, look-ahead bias tests (confirming future prices/volatility do not alter features or labels), contract-locking tests (verifying exit tracks the entry `contract_id` even when spot moves across strikes), and Compliance-agent tests ensuring conditional scenarios never display `success_rate` as probability or output a single "optimal pick".
- `M00` `/spec-verify` includes tests verifying invalid/below-intrinsic quotes yield `iv_status = INVALID` (never cross-contract `ffill`).

## Pros and Cons of the Options

### Option 1: Read-only `legacy/` + Clean TDD Re-implementation
- **Good:** Enforces `ADR-001` boundaries and `CR-TDD-001`; fixes all 20 bugs cleanly; zero risk of accidental side-effecting imports.
- **Neutral:** Keeps `legacy/` in git for reference.
- **Bad:** Small upfront coding effort (already minimal since prototypes are ~380 lines total).

### Option 2: Refactor `legacy/` in Place
- **Good:** Marginally faster to copy lines initially.
- **Neutral:** Fewer files.
- **Bad:** High risk of leaking NSE conventions, look-ahead bugs, and compliance violations into production code.

### Option 3: Discard Completely
- **Good:** Cleanest repo.
- **Neutral:** None.
- **Bad:** Loses auditability of why specific bugs (e.g., jade lizard vs. butterfly, strike re-ranking, stop-first rule) were addressed.

## More Information

- Related ADRs: [ADR-001](ADR-001-market-agnostic-core.md), [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md)
- Related baseline: [BASELINE.md](../BASELINE.md)
- Legacy reference files (outside `agentkit/`): `legacy/copi.py`, `legacy/simulated_trades.py`, `legacy/README.md`
