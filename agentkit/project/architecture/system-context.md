---
status: In Review
locked: false
version: 0.2
---
# System Context Architecture

> **Positioning:** Analytics and education only. Never issues buy/sell/hold advice, price targets, or personalized recommendations. See [BASELINE.md](../BASELINE.md) and [ADR-001](../adr/ADR-001-market-agnostic-core.md)–[ADR-009](../adr/ADR-009-compliance-guardrail-design.md).

## C4 Level 1 — System Context & Trust Boundaries

```mermaid
flowchart TB
  subgraph ExternalUsers["External Users (Public Internet)"]
    Retail["Retail Options Trader\n(Auto-created single-member org)"]
    OrgUser["Future Org / Team / White-Label User\n(Multi-member org via config)"]
    Admin["Platform Admin\n(Support / Compliance / Ops)"]
  end

  subgraph IdentityZone["Identity Trust Boundary (Microsoft Azure)"]
    Entra["Microsoft Entra External ID\n(OIDC / OAuth2, custom domains & branding,\nauthoritative org & role claims)"]
  end

  subgraph AppBoundary["Options Copilot Trust Boundary (Azure VNet / ACA)"]
    SPA["Angular Frontend\n(AgentKit Dashboard Shell,\nAuthorization Code + PKCE)"]
    API["Options Copilot Backend\n(Python 3.12 + FastAPI Modular Monolith,\nDeterministic Engines + 3-Layer Compliance)"]
    Worker["Background Worker & Outbox Relay\n(Backfill, Feature Build, Event Relay)"]
    DB[("PostgreSQL 16 + pgvector\n(Shared market data + RLS tenant data +\nOutbox + Immutable Audit Log)")]
    Redis[("Redis\n(Cache, rate limits, token budgets)")]
    KV["Azure Key Vault\n(Runtime secrets & API keys)"]
    OTel["OpenTelemetry Collector / Monitoring\n(Traces, metrics, structured logs)"]
  end

  subgraph VendorZone["External Market Data Providers (TBD per ADR-008)"]
    USDaily["US Daily / Delayed Feed\n(EOD or >=15-min delayed)"]
    USHist["US Historical Backfill & Events\n(PIT chains, OI, actions, earnings)"]
    FutureMkt["Future CA (TMX) / IN (NSE)\n(Disabled stubs; IN >=30d lag)"]
  end

  subgraph AIZone["External AI Inference Boundary (Azure)"]
    AOAI["Azure OpenAI Service\n(Default candidate per ADR-007;\nno-training / zero-retention verified)"]
  end

  Retail -->|HTTPS| SPA
  OrgUser -->|HTTPS| SPA
  Admin -->|HTTPS + MFA| SPA

  SPA -->|OIDC PKCE| Entra
  SPA -->|"HTTPS + Bearer JWT + X-Tenant-Id"| API

  API -->|JWKS / OIDC verify| Entra
  API --> DB
  API --> Redis
  API -->|Managed Identity| KV
  API -->|"TLS via AI Gateway\n(no raw secrets/unnecessary PII)"| AOAI
  API --> OTel

  Worker --> DB
  Worker --> Redis
  Worker -->|Managed Identity| KV
  Worker -->|HTTPS| USDaily
  Worker -->|HTTPS| USHist
  Worker -.->|"Disabled (enabled: false)"| FutureMkt
  Worker --> OTel
```

## Actors & Personas

| Actor | Tenancy & Access | Primary Interactions |
|---|---|---|
| **Retail Options Trader** | Auto-created **single-member organization** at signup ([ADR-005](../adr/ADR-005-production-grade-from-day-one.md)) | Queries historical similarity (`M01`), inspects contract liquidity/pricing (`M02`), compares strategies (`M03`), uploads personal portfolio/journal (`M04`), asks educational attribution questions (`M05`). |
| **Future Org / Team / White-Label User** | Multi-member org enabled via configuration (no schema redesign); custom domain/branding via Entra External ID ([ADR-006](../adr/ADR-006-identity-provider.md)) | Same analytical features with role-scoped entitlements (`FeatureGuard` + backend RBAC) and org switcher (`X-Tenant-Id`). |
| **Platform Admin** | `PLATFORM_SUPER_ADMIN` / support roles (`ui-shell.json`) | Manages org entitlements, monitors ingestion/outbox/audit health, rotates vault secrets; never bypasses compliance logging. |

## External Systems

| System | Role | Governance / ADR |
|---|---|---|
| **Microsoft Entra External ID** | Managed CIAM IdP issuing signed OIDC/OAuth2 JWTs with authoritative org/role claims. | [ADR-006](../adr/ADR-006-identity-provider.md) |
| **US Market Data Vendors (TBD)** | Split-vendor facade behind `UsMarketDataAdapter` (daily EOD/15-min delayed + historical PIT backfill + corporate actions/earnings). **No production ingest until signed.** | [ADR-003](../adr/ADR-003-us-market-data-vendor.md), [ADR-008](../adr/ADR-008-us-vendor-contract.md) *(Proposed)* |
| **Azure OpenAI Service** | Default candidate behind internal `LLMProvider` port & AI gateway for constrained explanation generation and Layer 3 compliance judge. | [ADR-007](../adr/ADR-007-llm-provider-and-ai-gateway.md), [ADR-009](../adr/ADR-009-compliance-guardrail-design.md) |
| **Azure Key Vault** | Stores DB credentials, Redis auth, IdP client secrets, vendor API keys, and LLM keys. Zero hardcoded secrets (`CR-SEC-002`). | [ADR-005](../adr/ADR-005-production-grade-from-day-one.md) |
| **Risk-Free Rate Source** | Point-in-time US Treasury par yield curve (and future CA/IN T-bill curves per market profile YAML). | [ADR-001](../adr/ADR-001-market-agnostic-core.md), [ADR-004](../adr/ADR-004-legacy-prototype-reuse.md) |

## Trust Boundaries & Security Controls

1. **Public Internet → Angular SPA / Backend API:** TLS 1.2+ only. Backend validates JWT signature (`iss`, `aud`, `exp`, `nbf`) on every protected route (`401` on invalid/expired).
2. **Tenant-Resolution Boundary (API):** IdP token claims are authoritative; `X-Tenant-Id` selects **only** among orgs in the token claims. Mismatch returns **`403 Forbidden` + immutable audit log entry** ([ADR-005](../adr/ADR-005-production-grade-from-day-one.md)).
3. **API / Worker → PostgreSQL 16:** Private networking (VNet integration / private endpoint). Every tenant-scoped table enforces **PostgreSQL RLS** as defense-in-depth (`SET LOCAL app.current_tenant_id`).
4. **Backend → Azure OpenAI (AI Gateway):** Only structured, deterministic context payloads and redacted user prompts cross this boundary. Raw secrets and unnecessary PII are stripped before egress; strict no-training / zero-retention terms apply ([ADR-007](../adr/ADR-007-llm-provider-and-ai-gateway.md)).
5. **Worker → External Market Data Vendors:** Egress-only HTTPS with API keys injected from Key Vault. Vendor responses are validated and mapped into the canonical schema inside the adapter; vendor licensing & `data_delay_policy` are enforced before display.
6. **Market Access Gate:** Requests for any market where `enabled: false` (or `go_live: false` in production) are rejected at the API boundary.

## Explicitly Excluded (Non-Goals)

No broker connections, no order-routing gateways, no autotrading webhooks, no signal-selling feeds, and no live OPRA tick streaming in the first release.
