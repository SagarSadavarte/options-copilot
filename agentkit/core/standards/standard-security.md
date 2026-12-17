---
id: standard-security
version: 1.0.0
applies_to: ["**/*"]
---
# Application Security Standard (OWASP Top 10 2021 / ASVS 4.0 L2)

Target: **OWASP ASVS Level 2** for all services.

## Rules
| # | Rule | OWASP Top 10 | ASVS L2 |
|---|---|---|---|
| 1 | MUST deny by default. MUST authorize every request server-side by tenant + role/permission. MUST check object-level ownership. | A01 Broken Access Control | V4 |
| 2 | MUST use TLS 1.2+ everywhere, and AES-256-GCM at rest for sensitive data. MUST NOT write custom crypto. MUST hash passwords with Argon2id/bcrypt (if stored at all). | A02 Cryptographic Failures | V6, V9 |
| 3 | MUST use parameterized queries / ORM bind params. MUST encode output by context. MUST validate input with allow-lists. | A03 Injection | V5 |
| 4 | MUST threat-model (STRIDE) every new module during design. Abuse cases MUST be in requirements. | A04 Insecure Design | V1 |
| 5 | MUST use hardened defaults: no default creds, no debug in prod, security headers (CSP, HSTS, X-Content-Type-Options, frame-ancestors), CORS allow-list. | A05 Security Misconfiguration | V14 |
| 6 | MUST pin dependencies and scan them (SCA) on every build. Critical/high CVEs block release. MUST generate an SBOM. | A06 Vulnerable Components | V14.2 |
| 7 | MUST use OIDC/OAuth2 via the central IdP, with MFA for privileged users, short-lived tokens, and server-side session invalidation. | A07 Identification & Auth Failures | V2, V3 |
| 8 | MUST sign artifacts and verify them in CI/CD. MUST NOT deserialize untrusted data into polymorphic types. | A08 Software & Data Integrity | V10, V5.5 |
| 9 | MUST write audit logs for auth, authz failures, and admin and data-export actions, with tenantId, actor, and correlationId. MUST NOT log secrets or PII. | A09 Logging & Monitoring Failures | V7 |
| 10 | MUST validate outbound URLs against an allow-list. MUST block metadata/internal IPs. | A10 SSRF | V12.6 |
| 11 | MUST NOT hardcode secrets. Use a secret manager and rotate secrets. | — | V6.4 |
| 12 | MUST enforce file upload limits: size, type by magic bytes, malware scan, and storage outside the webroot. | — | V12 |

## Examples
```java
// GOOD
jdbc.query("SELECT * FROM invoices WHERE tenant_id = ? AND id = ?", mapper, tenant, id);
// BAD
jdbc.query("SELECT * FROM invoices WHERE id = '" + id + "'", mapper);
```

## Tooling
- SAST: Semgrep / SonarQube security rules / CodeQL. SCA: OWASP Dependency-Check / Snyk / Trivy.
- Secrets: gitleaks (pre-commit + CI). DAST: OWASP ZAP baseline on staging.
- SBOM: CycloneDX. Signing: Sigstore cosign.
