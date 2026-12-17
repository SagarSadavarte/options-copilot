---
id: CR-SEC-001
title: Secure by Default
severity: blocker
applies_to: [all-agents, production-code, infrastructure, apis]
---
# CR-SEC-001: Secure by Default

## Statement
All code must follow OWASP Top 10, OWASP API Security Top 10 and the OWASP ASVS level set by the project. Security controls are designed into the spec. They are not added afterwards.

## Rationale
Agents produce code quickly and at volume. A single insecure pattern gets copied everywhere. A secure baseline that is checked mechanically keeps the risk down.

## MUST
- Validate all input at trust boundaries: type, length, format and range. Prefer allow-lists.
- Use parameterized queries or ORM bindings. Never build queries by concatenating strings.
- Enforce authentication on every non-public endpoint, and authorization (capability/role/ownership) **server-side** on every request.
- Check object-level authorization (BOLA/IDOR) on every resource access.
- Encode output for its context (HTML, JSON, logs) to prevent injection.
- Use vetted crypto libraries and TLS 1.2+. Hash passwords with Argon2id, bcrypt or scrypt.
- Log security events (authn/authz failures, privilege changes) without logging secrets or PII.
- Apply rate limiting and payload size limits to public APIs.
- Return generic error messages to clients and keep the detail in server logs.
- Document threats and mitigations in the `design.md` Security section.

## MUST NOT
- Turn off TLS verification, CSRF protection or security headers.
- Trust client-supplied identity, role or tenant fields without checking them against the authenticated principal.
- Expose stack traces, internal IDs or query details in API responses.
- Use `eval`, dynamic deserialization of untrusted data, or shell execution with user input.
- Write your own cryptography.

## Examples
**Compliant**
```java
jdbc.query("SELECT * FROM item WHERE id = ? AND tenant_id = ?", mapper, id, ctx.tenantId());
```
**Violating**
```java
jdbc.query("SELECT * FROM item WHERE id = '" + id + "'", mapper);
```

## How agents verify
- Run the SAST/dependency-scan commands from `project.yaml`, if defined.
- Work through `checklists/security-review.md` for any change that touches authn/z, data access, APIs or infrastructure.
- Grep the diff for risky patterns: string-built SQL, `verify=False`, `permitAll`, `eval(`.

## Exceptions process
Write an ADR that records the risk, compensating controls and expiry date. A human security reviewer must approve it. Track the exception in the project risk register.
