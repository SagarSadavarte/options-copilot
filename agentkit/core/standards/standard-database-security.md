---
id: standard-database-security
version: 1.0.0
applies_to: ["**/db/**", "**/migrations/**", "**/repository/**", "**/repositories/**", "**/*.sql"]
---
# Database Security Standard

All relational and analytical data stores MUST enforce defense-in-depth at the database layer—never rely solely on application-level checks.

## Rules
1. **Least privilege**: MUST use separate database roles for schema migrations (DDL) and runtime application traffic (DML only: `SELECT`, `INSERT`, `UPDATE`, `DELETE` on required schemas). Runtime roles MUST NOT be superusers, bypass RLS, or own tables.
2. **Row-Level Security (RLS)**: MUST enable and force RLS (`ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`) on every multi-tenant table, scoping rows to a transaction-local tenant context (`SET LOCAL app.tenant_id = ...`).
3. **Parameterized queries**: MUST use parameterized queries / prepared statements / ORM bind parameters for all dynamic values. MUST NEVER concatenate untrusted input into SQL; dynamic identifiers (e.g., sort columns) MUST be validated against an explicit allow-list.
4. **Encryption in transit**: MUST require TLS (`sslmode=verify-full` or equivalent) for all database connections, including application pools, migrations, replicas, and backup streams.
5. **Encryption at rest**: MUST encrypt database storage volumes, WAL/transaction logs, snapshots, and backups with KMS-managed AES-256 keys. Highly sensitive PII or secrets columns SHOULD use application-level envelope encryption (AEAD / AES-256-GCM).
6. **Secret management & rotation**: MUST load database credentials from a secret manager or short-lived IAM/OIDC tokens—never from source code or plain-text config. MUST support zero-downtime automated rotation (overlapping dual credentials or ephemeral leases) at least every 90 days.
7. **Audit logging**: MUST enable immutable database audit logging (e.g., `pgaudit`) for DDL changes, role/permission changes, authentication failures, and privileged/bulk reads, shipped to a central SIEM.
8. **Network isolation**: MUST deploy databases in private subnets with no public internet exposure, restricting ingress to authorized application subnets and audited break-glass bastions only.
9. **Backup & non-prod hygiene**: MUST encrypt and verify backups via periodic restore tests. MUST NOT copy unmasked production data into development, QA, or staging environments.
10. **Connection & lock safety**: SHOULD enforce statement timeouts, idle-in-transaction timeouts, connection pool caps, and lock timeouts on migrations to prevent availability impact.

## Examples
```sql
-- GOOD: forced RLS with transaction-scoped tenant context and least-privilege role
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON invoices
  USING (tenant_id = current_setting('app.tenant_id', true)::uuid)
  WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid);

GRANT SELECT, INSERT, UPDATE, DELETE ON invoices TO app_runtime;
```

```java
// GOOD: parameterized query inside a transaction that sets app.tenant_id
jdbc.query("SELECT id, total FROM invoices WHERE id = ?", mapper, invoiceId);

// BAD: string concatenation + superuser connection + no TLS
jdbc.query("SELECT * FROM invoices WHERE status = '" + status + "'", mapper);
```

## Tooling
- Audit: `pgaudit` (or native cloud DB audit logs) forwarded to SIEM.
- IaC/Compliance: Checkov / tfsec / Trivy (enforce private subnets, TLS, KMS encryption, backup retention).
- Secrets: HashiCorp Vault / cloud secret manager with automated rotation or IAM DB auth.
- Static/CI: Semgrep SQL-injection rules; migration linter verifying RLS policies on new tenant-scoped tables.
