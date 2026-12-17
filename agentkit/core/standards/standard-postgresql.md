---
id: standard-postgresql
version: 1.0.0
applies_to: ["**/db/migration/**", "**/*.sql", "**/infrastructure/persistence/**"]
---
# PostgreSQL Standard

## Rules
### Naming
1. MUST use `snake_case`, with plural table names (`invoices`) and singular column names. Primary key is `id`. Foreign keys are `<entity>_id`.
2. MUST name constraints and indexes explicitly: `pk_<table>`, `fk_<table>_<ref>`, `uq_<table>_<cols>`, `ix_<table>_<cols>`, `ck_<table>_<rule>`.

### Migrations
3. MUST manage all schema changes with Flyway (`V<yyyymmddHHmm>__<description>.sql`). MUST NOT change schemas manually.
4. MUST NOT edit an applied migration. Fix forward with a new one.
5. MUST make migrations backward compatible (expand → migrate → contract) for zero-downtime deploys.
6. MUST create indexes on large tables with `CREATE INDEX CONCURRENTLY` (in a non-transactional migration).

### Ownership & Tenancy
7. MUST use one schema (or database) per service. A service MUST NOT read or write another service's schema. MUST NOT join across services or databases; integrate through APIs or events.
8. MUST include `tenant_id uuid NOT NULL` on every tenant-owned table, as the leading column of composite indexes and unique keys.
9. MUST enable Row-Level Security on tenant tables, with a policy on `current_setting('app.tenant_id')`. The app role MUST NOT be the table owner or `BYPASSRLS`.

### Types
10. MUST use `uuid` primary keys generated as UUIDv7, in the app or by `uuidv7()` on PG 18+. MUST NOT use sequential IDs that are exposed externally.
11. MUST use `timestamptz` for all timestamps, stored in UTC. Every table has `created_at` and `updated_at`.
12. MUST use `numeric(19,4)` (or integer minor units) for money. Never `float` or `real`.
13. SHOULD use `text` with `CHECK` constraints over `varchar(n)`. Use `jsonb` only for genuinely schemaless data.

### Data lifecycle
14. Soft delete is opt-in per aggregate. Where used: a `deleted_at timestamptz NULL` column, partial indexes `WHERE deleted_at IS NULL`, and queries/RLS that exclude deleted rows. Hard delete MUST be supported for GDPR erasure.
15. MUST add optimistic locking (`version bigint`) on mutable aggregates.

### Performance
16. MUST index every foreign key and every frequent filter/sort column. MUST check new queries with `EXPLAIN (ANALYZE, BUFFERS)`.
17. MUST NOT use `SELECT *` in application queries. MUST paginate (keyset preferred).

## Examples
```sql
-- GOOD
CREATE TABLE invoices (
  id          uuid PRIMARY KEY,
  tenant_id   uuid NOT NULL,
  customer_id uuid NOT NULL,
  amount      numeric(19,4) NOT NULL CONSTRAINT ck_invoices_amount CHECK (amount >= 0),
  version     bigint NOT NULL DEFAULT 0,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  deleted_at  timestamptz
);
CREATE INDEX ix_invoices_tenant_customer ON invoices (tenant_id, customer_id) WHERE deleted_at IS NULL;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON invoices
  USING (tenant_id = current_setting('app.tenant_id')::uuid);

-- BAD
CREATE TABLE Invoice (ID serial, Amount float, Created timestamp);  -- no tenant, float money, no tz
SELECT * FROM billing.invoices i JOIN crm.customers c ON ...;        -- cross-service join
```

## Tooling
- Flyway validate in CI. `squawk` or `strong_migrations`-style linting for unsafe DDL.
- Testcontainers tests that assert RLS blocks cross-tenant reads.
- `pg_stat_statements` monitoring.
