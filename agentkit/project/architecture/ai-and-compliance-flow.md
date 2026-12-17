---
status: In Review
locked: false
version: 0.1
---
# AI & Three-Layer Compliance Flow

> Implements `CR-AI-001` (deterministic engines calculate; AI explains), [ADR-007](../adr/ADR-007-llm-provider-and-ai-gateway.md) (`LLMProvider` port & AI gateway), and [ADR-009](../adr/ADR-009-compliance-guardrail-design.md) (3-layer defense-in-depth, fail-closed Compliance guardrail). **No unreviewed LLM prose ever reaches the user.**

## End-to-End Request Sequence

```mermaid
sequenceDiagram
  autonumber
  actor User as User (Angular Shell)
  participant API as FastAPI + Auth/Tenant MW
  participant App as Application Use Case
  participant Eng as Deterministic Engines
  participant GW as AI Gateway (Templates + Slot Fill)
  participant Regex as Layer 2: Regex Pre-Filter
  participant Judge as Layer 3: LLM Classifier Judge
  participant Audit as Immutable Audit Log (PG)
  participant DB as PostgreSQL (RLS)

  User->>API: Request (Bearer JWT + X-Tenant-Id)
  API->>API: Validate JWT (Entra JWKS) & X-Tenant-Id in token orgs
  alt X-Tenant-Id mismatch
    API->>Audit: INSERT SECURITY_TENANT_MISMATCH (403)
    API-->>User: 403 Forbidden
  end

  API->>App: Invoke use case (resolved tenant_id, market_code)
  App->>App: Check market enabled/go_live, regulatory_mode, entitlements
  App->>Eng: Compute deterministic analytics (PIT data only)
  Eng->>DB: Read shared market data / RLS tenant data
  DB-->>Eng: Canonical rows
  Eng-->>App: Structured deterministic payload (Greeks, stats, sample_size, date_range)

  Note over App,GW: Layer 1 — Constrained Generation (CR-AI-001)
  App->>GW: Generate explanation (payload + prompt_version)
  GW->>GW: Check Redis token budget & redact secrets/unnecessary PII
  GW->>GW: Render versioned template; slot-fill tickers, strikes & numbers from payload
  GW->>GW: Call LLMProvider (pinned model_version) for explanatory prose
  GW->>GW: Validate output against strict Pydantic/JSON schema
  GW-->>App: Candidate explanation text

  alt LLM call timeout / error / invalid schema
    App->>App: Select safe deterministic fallback template
    App->>Audit: INSERT AI_OUTPUT + COMPLIANCE_VERDICT (FALLBACK, profile_version)
    App-->>API: Deterministic payload + safe fallback + disclaimer
    API-->>User: 200 OK (with "explanation temporarily unavailable")
  else Candidate text produced
    Note over App,Regex: Layer 2 — Deterministic Regex Pre-Filter
    App->>Regex: Evaluate compliance_profile.rules (profile_version)
    Regex-->>App: PASS or BLOCK (triggered_rules)

    opt Layer 2 == PASS
      Note over App,Judge: Layer 3 — Fail-Closed LLM Classifier Judge
      App->>Judge: Classify candidate against written rubric (rubric_version)
      Judge-->>App: PASS, BLOCK (rubric_clause), or ERROR/TIMEOUT
    end

    alt Layer 2 == PASS and Layer 3 == PASS
      App->>Audit: INSERT APPROVED (model_version, prompt_version, rubric_version, profile_version)
      App-->>API: Deterministic payload + approved prose + disclaimer
      API-->>User: 200 OK
    else BLOCK (Layer 2 or Layer 3) or Judge ERROR/TIMEOUT
      App->>Audit: INSERT initial BLOCK/ERROR attempt (profile_version)
      Note over App,GW: Fail-Closed: Rewrite Once
      App->>GW: Constrained rewrite once (cite violation + original payload)
      GW-->>App: Rewritten candidate (or ERROR)
      App->>Regex: Re-evaluate Layer 2
      opt Layer 2 == PASS
        App->>Judge: Re-evaluate Layer 3
      end
      alt Rewrite PASSES both Layer 2 and Layer 3
        App->>Audit: INSERT REWRITTEN (profile_version)
        App-->>API: Deterministic payload + rewritten prose + disclaimer
        API-->>User: 200 OK
      else Rewrite BLOCKED or any ERROR/TIMEOUT
        App->>App: Select safe deterministic fallback template
        App->>Audit: INSERT REJECTED_FALLBACK (profile_version)
        App-->>API: Deterministic payload + safe fallback + disclaimer
        API-->>User: 200 OK (safe deterministic summary only)
      end
    end
  end
```

## Key Invariants of This Flow

1. **Deterministic numbers first:** Even if every LLM call fails, the deterministic payload (Greeks, IV, `Contract Liquidity & Pricing Profile`, historical similarity distributions, sample size, date range, worst drawdown) is still computed and returned safely with a pre-approved deterministic summary template.
2. **Slot-filling (Layer 1):** Tickers, strikes, expiries, dates, and numbers are injected from the deterministic payload into versioned templates — the LLM is never trusted to copy or invent numbers.
3. **Rewrite cap = 1:** At most **one** rewrite attempt per request. No unbounded retry loops that inflate latency or token cost.
4. **Fail-closed (Layer 3):** Any Layer 3 timeout, network error, rate-limit, or schema validation failure is treated identically to `BLOCK` → safe deterministic fallback.
5. **Auditability with `profile_version`:** Every verdict (initial pass, initial block, rewrite, fallback) is persisted in the append-only `audit_log` with `market_code`, `profile_version`, `model_id`, `model_version`, `prompt_version`, `rubric_version`, `triggered_rules`, `verdict`, and `tenant_id`.
6. **Required disclaimer & labels:** Every response appends the active market's `compliance_profile.disclaimer_text` and `required_labels` (e.g., *"historical, not a prediction"*, *"educational use only — lagged data"* for India, *"user's assumption"* for blended conditional scenarios).
