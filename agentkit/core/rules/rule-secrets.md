---
id: CR-SEC-002
title: No Hardcoded Secrets
severity: blocker
applies_to: [all-agents, all-files]
---
# CR-SEC-002: No Hardcoded Secrets

## Statement
Secrets (passwords, API keys, tokens, private keys, connection strings with credentials, signing keys) must never appear in source code, config files, tests, docs, logs or commit history.

## Rationale
Once a secret is committed, treat it as compromised. Git history persists, and secret scanners and attackers trawl public and leaked repositories constantly.

## MUST
- Load secrets at runtime from a secret manager or from environment variables injected by the platform.
- Use clearly fake placeholders in samples, e.g. `${DB_PASSWORD}` or `<your-api-key>`.
- Keep `.env` and local credential files in `.gitignore`. Commit `.env.example` with placeholders only.
- Mask secrets in logs, error messages and telemetry.
- Use generated, ephemeral credentials in tests (Testcontainers, mocks).
- If a secret leaks: **stop, tell the human, and rotate it**. Deleting it in a new commit is not enough.

## MUST NOT
- Hardcode credentials, even "temporary" or "dev-only" ones.
- Print or echo secret values in agent output or commands.
- Read secret files that the task does not need.
- Commit real tokens in test fixtures, HTTP recordings or screenshots.

## Examples
**Compliant**
```yaml
spring.datasource.password: ${DB_PASSWORD}
```
**Violating**
```yaml
spring.datasource.password: Sup3rS3cret!
```

## How agents verify
- Scan the diff for high-entropy strings and known key patterns (`AKIA`, `-----BEGIN`, `ghp_`, `sk-`, `xox`).
- Run the secret-scan command from `project.yaml` (e.g. gitleaks) if one is defined.
- Confirm that new config keys reference environment variables or the secret manager.

## Exceptions process
None for real secrets. Non-secret public identifiers (e.g. OAuth client IDs designed to be public) can be committed, but the design spec must document them.
