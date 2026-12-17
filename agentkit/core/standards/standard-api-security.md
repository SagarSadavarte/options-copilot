---
id: standard-api-security
version: 1.0.0
applies_to: ["**/api/**", "**/controller/**", "**/controllers/**", "**/routes/**", "**/openapi*.yaml", "**/openapi*.json"]
---
# API Security Standard (OWASP API Security Top 10 2023)

All external and internal APIs MUST satisfy the controls below, mapped to the **OWASP API Security Top 10 (2023)**.

## Rules
| # | Rule | OWASP API Top 10 |
|---|---|---|
| 1 | MUST enforce object-level authorization server-side on every read and mutation by scoping queries to the authenticated `tenantId` and subject permissions. MUST return `404` for cross-tenant or unauthorized object IDs to prevent enumeration. | API1:2023 BOLA |
| 2 | MUST authenticate every non-public endpoint with short-lived, cryptographically verified tokens (validate signature, `iss`, `aud`, `exp`, `nbf`, and `alg` allow-list). MUST enforce MFA for privileged flows and rate-limit auth endpoints. | API2:2023 Broken Authentication |
| 3 | MUST use explicit request/response DTOs—never bind raw domain/database entities to payloads. MUST filter response fields by caller role to prevent excessive data exposure and mass assignment. | API3:2023 BOPLA |
| 4 | MUST enforce per-tenant and per-IP rate limits, payload size caps, max pagination limits (`<= 100`), query complexity limits, and upstream timeouts. Return `429` with `Retry-After`. | API4:2023 Unrestricted Resource Consumption |
| 5 | MUST deny by default and enforce explicit role/permission checks on every endpoint, especially admin and internal actions. SHOULD isolate admin APIs behind separate routes or gateways. | API5:2023 BFLA |
| 6 | MUST protect sensitive business flows (bulk exports, invites, billing, credential resets) with idempotency keys, velocity limits, and abuse/bot detection or step-up auth. | API6:2023 Sensitive Business Flows |
| 7 | MUST validate any client-supplied URLs (webhooks, callbacks, imports) against an allow-list of schemes (`https`), ports, and resolved IPs. MUST block loopback, link-local, RFC 1918, and cloud metadata IPs. | API7:2023 SSRF |
| 8 | MUST enforce TLS 1.2+, strict CORS allow-lists (never `*` with credentials), restrictive HTTP methods, security headers, and RFC 9457 error responses without stack traces or internal details. | API8:2023 Security Misconfiguration |
| 9 | MUST register every endpoint in a versioned OpenAPI spec, reject undocumented routes/methods at the gateway, and formally deprecate and retire old versions (`Deprecation`, `Sunset`). | API9:2023 Improper Inventory Management |
| 10 | MUST validate and sanitize all third-party API responses against strict schemas, enforce timeouts and circuit breakers, and never blindly follow redirects or trust external payloads. | API10:2023 Unsafe Consumption of APIs |
| 11 | MUST validate `Content-Type` strictly (reject unexpected media types with `415`) and SHOULD use mTLS or signed service tokens for service-to-service API calls. | — |

## Examples
```java
// GOOD: tenant-scoped lookup + explicit DTO + 404 on cross-tenant miss
@GetMapping("/v1/invoices/{id}")
@PreAuthorize("hasAuthority('invoices:read')")
public InvoiceResponse getInvoice(@PathVariable UUID id, @AuthenticationPrincipal AuthContext auth) {
    Invoice inv = repo.findByTenantIdAndId(auth.tenantId(), id)
        .orElseThrow(NotFoundException::new);
    return InvoiceResponse.from(inv); // explicit projection, no internal fields
}

// BAD: unscoped lookup, raw entity binding, tenantId taken from request
@PutMapping("/v1/invoices/{id}")
public Invoice update(@PathVariable UUID id, @RequestBody Invoice body) {
    return repo.save(body); // mass assignment + BOLA + no authz check
}
```

## Tooling
- Gateway: rate limiting, payload size caps, OpenAPI schema validation, CORS enforcement.
- Static/Spec: Spectral OpenAPI security ruleset, Semgrep API/authz rules.
- Testing: automated cross-tenant BOLA/BFLA integration tests (assert `404`/`403`), OWASP ZAP API DAST scan on staging.
