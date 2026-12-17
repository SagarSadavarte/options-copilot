---
id: ADR-006
title: Identity Provider (Microsoft Entra External ID)
status: Accepted # Proposed | Accepted | Deprecated | Superseded by ADR-YYYY
date: 2026-12-17
decision_makers: [Sagar Sadavarte]
consulted: [Security Engineer, Enterprise Architect, Backend Engineer, Frontend Engineer]
informed: [Product Owner, QA Engineer]
---
# ADR-006: Identity Provider (Microsoft Entra External ID)

## Context and Problem Statement

`options-copilot` requires a production-grade Identity Provider (IdP) from day one ([ADR-005](ADR-005-production-grade-from-day-one.md)) supporting OIDC/OAuth2 JWT authentication, organization-based tenancy (with an auto-created single-member organization per retail user), RBAC roles, entitlements, and a configuration-only path to teams and white-label deployments (custom domains and branding). [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md) previously left "Keycloak or Microsoft Entra External ID" unresolved. We must select one IdP so `M00-platform` auth design and Terraform IaC have zero ambiguity.

## Decision Drivers

- **Low operational overhead:** Avoid self-hosting, patching, HA clustering, backup/restore, and CVE fire drills for an authentication server.
- **Azure-native integration:** The platform runs on Azure (Azure Container Apps → AKS, Azure Key Vault, Terraform IaC).
- **White-label & custom branding:** Support custom domains, branded login pages, and custom email templates via configuration for future team/white-label tenants.
- **Organization-based tenancy & authoritative claims:** Issue signed JWTs carrying authoritative user identity (`sub`), authorized organization IDs (`orgs` / `tid`), and RBAC roles so the backend never trusts client-supplied `X-Tenant-Id` headers alone.
- **Security & compliance:** MFA, passwordless/passkey support, brute-force protection, and standard OIDC/OAuth2 flows without hand-rolled password storage (`CR-SEC-001`).

## Considered Options

1. **Option 1 (Chosen):** **Microsoft Entra External ID** (managed Azure CIAM service).
2. **Option 2:** **Keycloak** (self-hosted open-source IAM deployed on Azure Container Apps / AKS + PostgreSQL).
3. **Option 3:** **Third-party SaaS IdP** (e.g., Auth0 / Okta CIC).

## Decision Outcome

**Chosen option:** **Option 1 — Microsoft Entra External ID**, because it is fully managed, Azure-native (seamless Terraform, Key Vault, and RBAC integration), and supports custom domains and branding for future white-label tenants without the operational burden of self-hosting Keycloak.

### Key Integration Details
- **Token & claim contract:** Backend validates OIDC/JWKS signatures, `iss`, `aud`, `exp`, and `nbf` on every protected request. Token claims are **authoritative** for the user's authorized organization(s) and roles; `X-Tenant-Id` selects **only** among organizations present in the token claims (mismatch → `403 Forbidden` + audit log; see [ADR-005](ADR-005-production-grade-from-day-one.md) and [BASELINE.md](../BASELINE.md)).
- **Auto-created single-member org:** On first signup/login, the backend provisioning hook (or post-authentication enrichment flow) creates a single-member organization and links the user idempotently before issuing/refreshing the org-scoped session (`M00-platform` `design.md` specifies exact flow and custom-claims extension).
- **Angular Dashboard Shell:** Integrates via standard OIDC/OAuth2 Authorization Code + PKCE (MSAL or standard OIDC library) feeding `AuthService` and `AuthInterceptor` (`Authorization: Bearer <token>` + `X-Tenant-Id`).
- **Pricing & tiers:** Verify Entra External ID monthly active user (MAU) free tier and MFA/custom-domain add-on pricing at signup (`TODO-verify`).

### Consequences

- **Good:** Zero IAM infrastructure to patch, scale, or maintain in HA; native Azure security baseline and Terraform provisioning.
- **Good:** Supports custom domains and white-label branding as configuration when B2B/white-label tenants are enabled.
- **Good:** Eliminates "Keycloak or Entra" ambiguity in `ADR-002`, `project.yaml`, and `M00-platform`.
- **Bad / Trade-off:** Tighter coupling to Azure's CIAM semantics (e.g., custom authentication extensions for custom org/role claims if a user belongs to multiple orgs).
- **Bad / Trade-off:** Less out-of-the-box flexibility than Keycloak for exotic fine-grained authorization or local offline Docker parity.
- **Mitigation:** Wrap JWT verification and claim extraction behind a narrow `AuthProvider` / `IdentityPort` interface in `M00` (`CR-DDD-001`). In local dev/CI tests, validate against a deterministic local OIDC/JWKS test fixture (never an auth bypass flag in production code).

### Confirmation

- `M00-platform` `design.md` defines the exact OIDC claim schema, custom-claims enrichment, and single-member org auto-provisioning flow.
- Terraform under `infra/` provisions Entra External ID app registrations/config without hardcoded client secrets (stored in Azure Key Vault).
- Integration tests verify valid token acceptance, expired/invalid signature rejection (`401`), and `X-Tenant-Id` mismatch rejection (`403` + audit event).

## Pros and Cons of the Options

### Option 1: Microsoft Entra External ID
- **Good:** Fully managed; Azure-native; built-in MFA/security; custom domains and branding for white-label; single Azure billing/IAM surface.
- **Neutral:** Multi-org custom claims require a small custom authentication extension or token-enrichment endpoint (`M00` design).
- **Bad:** Azure vendor dependency; confirm exact MAU/custom-domain limits (`TODO-verify`).

### Option 2: Keycloak *(Rejected)*
- **Good:** Open-source, no per-MAU license fee, rich native organization/realm support, runs identically in local Docker.
- **Neutral:** Standard OIDC/OAuth2.
- **Bad:** **Rejected due to self-hosting ops** — requires operating, scaling, backing up, upgrading, and rapidly patching a critical security service (plus dedicated HA DB/cache overhead) before the product even needs bespoke IAM customization.

### Option 3: Third-Party SaaS IdP (e.g., Auth0)
- **Good:** Managed, strong developer ergonomics, built-in Organizations feature.
- **Neutral:** Standard OIDC/OAuth2.
- **Bad:** Separate vendor contract outside Azure, steeper per-MAU/B2B-org pricing at scale (`TODO-verify`), and extra cross-cloud wiring for Terraform/Key Vault.

## More Information

- Related ADRs: [ADR-002](ADR-002-stack-pricing-and-standard-overrides.md), [ADR-005](ADR-005-production-grade-from-day-one.md)
- Related baseline: [BASELINE.md](../BASELINE.md)
- Related core rule: `CR-TENANT-001` ([rule-multi-tenancy.md](../../core/rules/rule-multi-tenancy.md)), `CR-SEC-001` ([rule-security.md](../../core/rules/rule-security.md))
