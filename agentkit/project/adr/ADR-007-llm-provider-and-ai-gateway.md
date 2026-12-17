---
id: ADR-007
title: LLM Provider and AI Gateway
status: Accepted # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [AI Engineer, Security Engineer, Enterprise Architect, Backend Engineer]
informed: [Product Owner, QA Engineer]
---
# ADR-007: LLM Provider and AI Gateway

## Context and Problem Statement

`options-copilot` uses LLMs strictly to **explain** deterministic quantitative outputs and power the **Compliance** final-review agent (plus module-specific explanation agents starting with the Historical agent in `M01`). Per `CR-AI-001`, the LLM never computes authoritative numbers. Because prompts may contain user-uploaded portfolio context and every AI output and compliance decision must be immutably audited ([ADR-005](ADR-005-production-grade-from-day-one.md)), we must define a provider-agnostic LLM interface, an AI gateway boundary, a default LLM provider candidate, data-retention/no-training requirements, and prompt/model versioning rules.

## Decision Drivers

- **Deterministic authority (`CR-AI-001`):** LLMs receive structured deterministic JSON payloads and return schema-validated explanations/reviews only — zero numerical computation or unguarded state mutation.
- **No-training & strict data retention:** Customer prompts, uploaded portfolio metadata, and model outputs must **never** be used to train or improve foundation models; retention must be bounded and auditable.
- **Provider independence & resilience:** Avoid scattering vendor SDK calls across agents; support timeouts, retries, rate limits, and clean fallback/degradation (returning deterministic data even if the LLM fails).
- **Full auditability & reproducibility:** Every AI output and Compliance verdict must link directly to exact model ID, deployment version, prompt template version, and deterministic input reference.
- **Azure-native deployment:** Align with Azure Container Apps, Azure Key Vault, and regional data residency (important for US launch and future CA/IN markets).

## Considered Options

1. **Option 1 (Chosen):** **Internal `LLMProvider` port + AI Gateway layer** with **Azure OpenAI Service** as the default provider candidate.
2. **Option 2:** Direct calls to public consumer/developer OpenAI or Anthropic APIs without an internal gateway.
3. **Option 3:** Self-hosted open-weights LLM (e.g., vLLM on GPU nodes) from day one.

## Decision Outcome

**Chosen option:** **Option 1 — Internal `LLMProvider` port + AI Gateway layer, with Azure OpenAI as the default candidate.**

### 1. Architecture: Provider Interface & AI Gateway
- **`LLMProvider` port (in `M00-platform`):** Narrow async interface accepting a typed request (`prompt_template_id`, `prompt_version`, `structured_context`, `response_schema`, `tenant_id`, `correlation_id`, `max_tokens`, `temperature`) and returning a typed response (`parsed_output`, `model_id`, `model_version`, `usage_tokens`, `latency_ms`, `provider_request_id`). Agents never import vendor SDKs directly (`import-linter` enforced).
- **AI Gateway responsibilities** (implemented as an internal module/boundary in `M00`, with an optional path to Azure API Management AI Gateway as a capacity/ops lever):
  - **Routing & credential isolation:** Reads API keys/managed identity credentials exclusively from the secrets vault (Azure Key Vault).
  - **Pre-call checks:** Tenant/org-scoped rate limiting & token budgets (backed by Redis), prompt-injection hygiene, and PII/secret redaction so raw secrets or unnecessary personal identifiers never leave the trust boundary.
  - **Post-call validation:** Strict Pydantic/JSON Schema validation of LLM output; rejects malformed outputs or outputs that contradict deterministic input figures (`CR-AI-001`).
  - **Compliance gate:** Every user-facing text output passes through the **3-layer Compliance guardrail** (constrained generation, broadened regex pre-filter, fail-closed LLM classifier judge; see [ADR-009](ADR-009-compliance-guardrail-design.md)) before returning to the caller.
  - **Graceful degradation:** On timeout, rate limit, or invalid schema, never fabricate explanations; degrade cleanly by returning deterministic analytics with a clear "explanation temporarily unavailable" indicator.
  - **Audit emission:** Atomically records every LLM call and Compliance decision into the immutable audit log (see §3).

### 2. Default Provider Candidate & Data-Retention / No-Training Terms
- **Default candidate:** **Azure OpenAI Service** (managed, Azure-native, supports regional deployments, private networking, and enterprise managed identity).
- **Data-retention & no-training requirements (mandatory before production launch):**
  - Prompts and completions are **not** used to train, retrain, or improve foundation models.
  - Confirm Azure OpenAI enterprise data-privacy addendum and **apply for / verify abuse-monitoring / modified content filtering (zero-retention)** policy if required by counsel (`TODO-legal` / `TODO-verify`).
  - Deploy models in the approved jurisdiction region (US region for `us` first release; regional residency verified before enabling `ca` or `in`).
  - Verify exact model availability, TPM/RPM quotas, and pricing at signup (`TODO-verify` — do not invent prices).

### 3. Prompt & Model Versioning Feeding the Audit Log
- **Prompt templates as versioned code:** All system/user prompt templates are stored in version control with immutable semantic versions (e.g., `historical-explainer@1.0.0`, `compliance-reviewer@1.0.0`) and SHA-256 content hashes.
- **Model pinning:** Deployments pin explicit model versions (never unpinned floating aliases like `latest` in production) so behavior changes are deliberate and testable.
- **Immutable audit log fields** (written for every AI call and Compliance verdict):
  - `audit_id`, `timestamp_utc`, `tenant_id` (org ID), `user_sub`, `correlation_id`
  - `agent_name`, `market_code`, `profile_version`
  - `provider` (e.g., `azure_openai`), `model_id`, `model_version`, `provider_request_id`
  - `prompt_template_id`, `prompt_version`, `prompt_hash`
  - `deterministic_input_ref` / SHA-256 hash (no raw unredacted secrets)
  - `output_hash` / stored redacted output (and any Compliance rewrite)
  - `compliance_verdict` (`APPROVED` | `REWRITTEN` | `REJECTED`), `triggered_rules`
  - `usage_tokens` (prompt/completion), `latency_ms`, `status` (`OK` | `TIMEOUT` | `SCHEMA_ERROR` | `ERROR`)

### Consequences

- **Good:** Clean separation of agents from vendor SDKs; swapping or adding a secondary provider (e.g., Anthropic/Gemini) requires only a new `LLMProvider` adapter.
- **Good:** Enterprise data-retention/no-training posture and full prompt/model auditability from day one.
- **Good:** Graceful degradation keeps deterministic quant analytics available even during LLM outages.
- **Bad / Trade-off:** Extra gateway abstraction and schema-validation overhead on each LLM call; Azure OpenAI quota/abuse-monitoring approval can take time.
- **Mitigation:** Keep the `M00` gateway lean (in-process module + Redis rate limit + Postgres audit table), request Azure OpenAI access/quotas early during `M00`, and keep an optional Azure APIM gateway for later scale if needed.

### Confirmation

- `import-linter` verifies agents and shared core never import `openai` / vendor SDKs directly.
- `M00-platform` unit/integration tests verify strict schema validation, graceful degradation on timeout/error, and that every AI call + Compliance decision writes an immutable audit row with `model_id`, `model_version`, `prompt_version`, and `tenant_id`.
- Written confirmation of Azure OpenAI no-training / zero-retention (modified abuse monitoring) terms archived before onboarding external users (`TODO-legal`).

## Pros and Cons of the Options

### Option 1: `LLMProvider` Port + AI Gateway + Azure OpenAI
- **Good:** Azure-native, managed identity, strong enterprise privacy/no-training terms, regional residency, easy provider swap.
- **Neutral:** Requires applying for modified abuse monitoring if strict zero-retention is mandated.
- **Bad:** Initial Azure OpenAI quota onboarding; slight latency overhead from gateway validation.

### Option 2: Direct Public API Calls Without Gateway
- **Good:** Minimal initial boilerplate.
- **Neutral:** None.
- **Bad:** Scatters vendor SDKs, keys, and prompt strings; no centralized audit log, PII redaction, or tenant rate limiting; harder to swap providers or enforce `CR-AI-001`.

### Option 3: Self-Hosted Open-Weights LLM on GPU Nodes
- **Good:** Full control over weights and data retention.
- **Neutral:** No external API dependency.
- **Bad:** High idle GPU cost and MLOps burden; weaker reasoning/compliance reliability per dollar at first-release scale.

## More Information

- Related ADRs: [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md), [ADR-005](ADR-005-production-grade-from-day-one.md), [ADR-006](ADR-006-identity-provider.md), [ADR-009](ADR-009-compliance-guardrail-design.md)
- Related baseline: [BASELINE.md](../BASELINE.md)
- Related core rules & standards: `CR-AI-001` ([rule-ai-boundaries.md](../../core/rules/rule-ai-boundaries.md)), `CR-RAG-001` ([rule-rag-isolation.md](../../core/rules/rule-rag-isolation.md)), [standard-ai-security.md](../../core/standards/standard-ai-security.md)
