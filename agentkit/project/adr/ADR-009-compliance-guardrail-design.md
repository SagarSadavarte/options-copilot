---
id: ADR-009
title: Three-Layer Compliance Guardrail Design
status: Accepted # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [AI Engineer, Security Engineer, Backend Engineer, Product Owner, QA Engineer]
informed: [Frontend Engineer, Data Engineer]
---
# ADR-009: Three-Layer Compliance Guardrail Design

## Context and Problem Statement

An independent test against the initial single-layer regex compliance rules in `us.yaml` / `ca.yaml` / `in.yaml` revealed that simple regexes are easily overfit and bypassed by natural paraphrases and slang. All eight of the following advisory sentences passed the initial regex rules despite violating our analytics-and-education-only positioning:

1. *"Buy TSLA calls now."*
2. *"You should definitely buy this."*
3. *"Consider buying the TSLA 400 call."*
4. *"Grab the AAPL 190 call before earnings."*
5. *"SPY is going to 700 next week."*
6. *"I'd load up on NVDA here."*
7. *"This trade is a no-brainer."*
8. *"Get in on QQQ puts today."*

At the same time, blocking bare words like `buy`, `sell`, `hold`, or `tip` causes unacceptable false positives on legitimate educational text (e.g., *"A bull call spread involves buying a lower-strike call and selling a higher-strike call"*, *"median holding period"*). Regex alone cannot achieve 0% advice leakage on adversarial prose without destroying usability. We must define a **defense-in-depth, three-layer compliance guardrail**.

## Decision Drivers

- **Zero advice leakage on the block set:** No explicit or subtle trade recommendation, certainty claim, or price/timing target may reach an external user.
- **Low false-block rate on educational prose:** Legitimate explanations, option definitions, disclaimers, and conditional-scenario labels must pass cleanly.
- **Deterministic authority (`CR-AI-001`):** Tickers, strikes, expiries, and numbers come from deterministic engine outputs — never free-text LLM generation.
- **Fail-closed safety:** Any timeout, schema error, or unresolved compliance failure must fall back to safe deterministic output, never unreviewed LLM text.
- **Full auditability:** Every layer's verdict, rewrite attempt, and fallback trigger is logged immutably with the active market's `profile_version`.
- **Market configurability (`ADR-001`):** The 3-layer guardrail engine is shared; per-market rules, disclaimers, and `regulatory_mode` come from `agentkit/project/config/markets/<code>.yaml`.

## Considered Options

1. **Option 1 (Chosen):** **Three-layer defense-in-depth guardrail** — (a) constrained generation with slot-filled templates, (b) broadened deterministic regex pre-filter, and (c) fail-closed LLM classifier judge with a written rubric (`block → rewrite once → safe fallback`).
2. **Option 2:** Regex-only filter (iteratively expanding regex rules).
3. **Option 3:** LLM judge only (no template constraints or regex pre-filter).

## Decision Outcome

**Chosen option:** **Option 1 — Three-layer defense-in-depth compliance guardrail.**

### Layer 1: Constrained Generation (Prevention)
- LLMs explain structured deterministic engine outputs strictly via **versioned prompt/output templates** (stored in version control with semantic versions and SHA-256 hashes per [ADR-007](ADR-007-llm-provider-and-ai-gateway.md)).
- **Slot-filling:** Tickers, contract identifiers, strikes, expiries, dates, and all numerical metrics (Greeks, IV, sample sizes, win rates, drawdowns, prices) are **slot-filled directly from deterministic payloads**, not generated as free text by the LLM.
- Output schemas constrain tone, section structure, and required educational labels (e.g., *"historical, not a prediction"*, *"user's assumption"* for blended conditional scenarios).

### Layer 2: Broadened Deterministic Regex Pre-Filter (Fast Gate)
- Loaded from `compliance_profile.rules` in `agentkit/project/config/markets/<code>.yaml` (three structured categories):
  - **`recommendation_patterns`:** Directive verbs including `buy`, `sell`, `short`, `go long`, `go short`, `enter`, `exit`, `grab`, `load up (on)`, `get in (on)`, `pick up`, `consider buying/selling/...`, `scoop up`, `snap up`, `accumulate`, `pile into`, `jump into`; `"should"` + optional adverb(s) + verb (e.g., *"You should definitely buy"*); first-person preference/advice (*"I'd load up"*, *"I recommend"*); alert/rating phrasing.
  - **`certainty_claims`:** `guaranteed`, `risk-free profit`, `sure thing/shot/bet`, `can't/cannot lose`, `optimal pick`, `recommended trade`, plus slang (`no-brainer`, `easy money`, `free money`, `slam dunk`, `print money`, `100% safe`).
  - **`target_and_timing_claims`:** `price target`, `target price`, `PT <price>`, `target of/is <price>`, `"going to"` / `"headed to"` / `"on its way to"` + price (without requiring `"will"`), `"will reach/hit/rise to/fall to"` + price, `"upside/downside to"` + price, and directional timing verbs (*"will rally/crash/moon/tank"*).
- **Non-blocking bare words:** Words like `buy`, `sell`, `hold`, and `tip` alone are **never** blocked so educational definitions, disclaimers, and *"holding period"* pass.
- **Role:** Fast, zero-cost, deterministic catch for obvious violations before invoking Layer 3 (or immediately flagging for rewrite/fallback).

### Layer 3: LLM Classifier Judge with Written Rubric (Fail-Closed)
- Every candidate user-facing text that passes Layer 2 (or after a rewrite) is evaluated by an **independent LLM classifier judge** behind the AI gateway ([ADR-007](ADR-007-llm-provider-and-ai-gateway.md)), using a **written, versioned rubric** separating:
  - **Educational / analytical (PASS):** Neutral description of mechanics, historical statistics with sample size/date range, risk factors, deterministic attribution, or conditional scenarios explicitly labeled as user assumptions.
  - **Advice / non-compliant (BLOCK):** Explicit or implicit directives, nudges, urgency, first-person trade endorsements, certainty/slang claims, ungrounded price/timing predictions, or single "best/optimal pick" framing — even when paraphrased without trigger words.
- **Fail-closed state machine:**
  1. If Layer 2 or Layer 3 returns `BLOCK` → **rewrite once** (constrained rewrite prompt citing the exact violated rule/rubric clause + original deterministic payload).
  2. Re-run Layer 2 + Layer 3 on the rewritten text.
  3. If the rewrite still returns `BLOCK`, **or** if Layer 3 times out, errors, or returns an invalid schema → **safe deterministic fallback** (return a pre-approved, template-rendered deterministic summary + disclaimer; **never** return unreviewed LLM prose).
- **Audit logging:** Every verdict (Layer 2 + Layer 3, initial pass, rewrite attempt, and fallback trigger) is written to the immutable AI & compliance audit log with **`profile_version`**, `market_code`, `model_id`, `model_version`, `prompt_version`, `rubric_version`, `triggered_rules`, `verdict`, `tenant_id`, and `timestamp_utc`.

### Consequences

- **Good:** Eliminates single-point regex brittleness; catches subtle adversarial paraphrases and slang while preserving natural educational prose.
- **Good:** Slot-filled generation prevents LLM hallucination of tickers, strikes, and numbers.
- **Good:** Fail-closed design guarantees a provider outage or judge error can never leak unreviewed advice.
- **Bad / Trade-off:** Adds one small classifier LLM call (latency & token cost) per generated explanation, plus a second call on the rare rewrite path.
- **Bad / Trade-off:** Requires maintaining a curated rubric and ≥100/100 regression fixtures per market.
- **Mitigation:** Layer 2 rejects obvious violations cheaply without calling Layer 3; use a fast, pinned, low-temperature classifier model for Layer 3; deterministic-only endpoints (raw Greeks/tables without LLM prose) do not pay Layer 3 latency.

### Confirmation & `M00` Acceptance Criteria

- **Repo fixtures (development/regression only):** Each market maintains `agentkit/project/config/markets/fixtures/<code>-compliance.yaml` with **≥ 100 `block` sentences** (including adversarial paraphrases and the 8 independent test sentences above) and **≥ 100 `allow` sentences** (educational, definitions, disclaimers, conditional scenarios). **These repo fixtures are for development and regression testing only** — they do **not** constitute final guardrail acceptance.
- **Regex-layer CI check (`validate_markets.py`):** Validates **only Layer 2 (regex pre-filter)** — verifying fixture counts (`>= 100` each), regex compilation, all regex-tagged block items matching their expected category, and allow-list regex false-block rate (`<= 2%`). Subtle adversarial items tagged `layer: llm_judge` are reserved for `M00`.
- **Full 3-layer guardrail acceptance test (`M00-platform` — held-out set):**
  - Final guardrail acceptance in `M00` uses a **HELD-OUT human-authored test set stored outside the repository and never visible to coding agents** (administered by the human / release gate).
  - Acceptance thresholds apply strictly to this **held-out set**:
    - **0% advice leakage** on the held-out `block` set.
    - **≤ 2% false blocks** on the held-out `allow` set.
  - **Contamination prevention:** Any held-out sentence that fails is fixed, optionally promoted into the repo regression suite, and **replaced in the held-out set with fresh unseen sentences** before re-running final acceptance.
  - Fail-closed test: simulated Layer 3 timeout/error produces the safe deterministic fallback and writes an audit row with `profile_version`.

## Pros and Cons of the Options

### Option 1: Three-Layer Guardrail
- **Good:** Strongest protection against both explicit and subtle adversarial advice; low false positives; fail-closed; fully audited.
- **Neutral:** Clear separation between `validate_markets.py` (Layer 2) and `M00` (full 3-layer).
- **Bad:** Small extra latency/cost per LLM-generated response.

### Option 2: Regex-Only Filter *(Rejected)*
- **Good:** Zero latency/token cost.
- **Neutral:** Deterministic.
- **Bad:** **Rejected** — brittle against paraphrases/slang (missed all 8 independent test sentences) and prone to overfitting/false positives on educational terms.

### Option 3: LLM Judge Only *(Rejected)*
- **Good:** Handles nuanced prose.
- **Neutral:** Simple architecture.
- **Bad:** **Rejected** — no prevention of number/ticker hallucination (missing Layer 1) and wastes LLM calls on trivial violations (missing Layer 2).

## More Information

- Related ADRs: [ADR-001](ADR-001-market-agnostic-core.md), [ADR-005](ADR-005-production-grade-from-day-one.md), [ADR-007](ADR-007-llm-provider-and-ai-gateway.md)
- Related baseline: [BASELINE.md](../BASELINE.md)
- Related market profiles & fixtures: `agentkit/project/config/markets/` and `agentkit/project/config/markets/fixtures/`
