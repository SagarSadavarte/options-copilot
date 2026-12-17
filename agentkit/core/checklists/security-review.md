# Security Review Checklist

> Run during Stage 02 (Design review) and Stage 05 (Verification) for every module. Any unchecked blocker halts release.

## 1. Authentication & Authorization
- [ ] Every endpoint, command, and job enforces authentication (fail closed by default).
- [ ] Fine-grained RBAC/ABAC checks are enforced on the server for every state-reading and state-mutating operation.
- [ ] Privilege escalation paths (IDOR, mass assignment, role tampering) are blocked and tested.

## 2. Multi-Tenancy Isolation (`CR-TENANT-001`)
- [ ] `tenantId` is derived solely from verified server-side auth context, never trusted from client input.
- [ ] Every tenant-owned table has `tenant_id`, composite indexing, and RLS or equivalent database-layer enforcement.
- [ ] Cache keys, object storage prefixes, message envelopes, and background jobs are explicitly tenant-scoped.
- [ ] Automated negative tests prove Tenant A cannot read, mutate, delete, or probe Tenant B's data.

## 3. Secrets & Cryptography (`rule-secrets.md`, `rule-security.md`)
- [ ] Zero hardcoded secrets, API keys, passwords, private keys, or tokens in code, configs, tests, or git history.
- [ ] Secrets are injected via the approved secret manager/runtime environment and rotatable.
- [ ] Sensitive data is encrypted in transit (TLS) and at rest; weak/deprecated algorithms are not used.

## 4. Input Validation & Injection Defense
- [ ] All external inputs (HTTP, events, files, webhooks) are validated against strict schemas and size limits.
- [ ] Database queries use parameterized statements/ORM bindings (no string-concatenated SQL).
- [ ] Output encoding, CSP/CORS policies, and safe deserialization protect against XSS, CSRF, SSRF, and injection.

## 5. AI & RAG Security (if applicable — `CR-AI-001`, `CR-RAG-001`)
- [ ] AI models do not perform authoritative calculations, approvals, or authorization decisions.
- [ ] AI outputs are strictly schema-validated and clearly labeled; failures degrade safely.
- [ ] Vector/keyword retrieval enforces mandatory `tenantId` and ACL pre-filtering (never post-filtering).
- [ ] Retrieved text is structurally isolated from system instructions to mitigate prompt injection.
- [ ] Automated RAG sentinel test proves zero cross-tenant retrieval or leakage.

## 6. Supply Chain, Logging & Audit
- [ ] All new dependencies are listed in `design.md`, vetted for license/vulnerabilities, and pinned.
- [ ] Security-relevant actions (auth failures, role changes, approvals, data exports) emit tamper-evident audit events.
- [ ] Logs, metrics, traces, and error responses scrub PII, tokens, and internal stack traces.
