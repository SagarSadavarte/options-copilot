---
id: standard-documentation
version: 1.0.0
applies_to: ["**/*.md", "**/docs/**", "**/*.java", "**/*.ts"]
---
# Documentation Standard

## Rules
1. MUST give every repo or service a `README.md` covering purpose, how to run locally, how to test, config/env vars, owners, and links to specs and runbooks.
2. MUST record significant decisions as ADRs (`docs/adr/NNNN-title.md`, MADR format: context, decision, consequences, status). ADRs are immutable once accepted; a new ADR supersedes an old one.
3. MUST keep API contracts in OpenAPI and event contracts in AsyncAPI, versioned with the code.
4. MUST document architecture with C4 diagrams (context + container at minimum) as code (Mermaid/PlantUML/Structurizr).
5. MUST maintain a runbook per service: alerts, dashboards, common failures, DLQ replay, rollback.
6. Code comments MUST explain *why*, not *what*. MUST give public APIs (Javadoc/TSDoc) non-obvious contracts: nullability, exceptions, side effects.
7. MUST NOT leave commented-out code or `TODO`s without a ticket ID (`TODO(ABC-123)`).
8. MUST update docs in the same PR as the behaviour change. A PR is not done otherwise.
9. MUST keep a `CHANGELOG.md` (Keep a Changelog) for published libraries and APIs.
10. SHOULD write in plain English with short sentences and active voice. Use Markdown with front-matter for agent-consumed docs.

## Examples
```java
// GOOD
/** Approves the invoice. Idempotent: re-approving an approved invoice is a no-op.
 *  @throws InvoiceAlreadyPaidException if the invoice is paid */
// BAD
// increment i
i++;
// TODO fix later
```

## Tooling
- markdownlint, Vale (style), lychee (dead links), Mermaid rendering in CI.
- PR template checkbox: "Docs updated".
