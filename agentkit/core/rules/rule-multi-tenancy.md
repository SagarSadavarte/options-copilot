---
id: CR-TENANT-001
title: Multi-Tenancy Isolation
severity: blocker
applies_to: [all-agents, all-modules, persistence, api, messaging, caching]
---
# CR-TENANT-001: Multi-Tenancy Isolation

## Statement
In any multi-tenant system, every request, query, cache entry, file object, background job and event must be strictly scoped to an authenticated tenant context. Cross-tenant data access is a critical security failure.

## Rationale
A single missing `WHERE tenant_id = ?` clause, unprefixed cache key, or client-supplied tenant header can leak one customer's data to another. Isolation must be enforced by default across every layer—not left to developer memory.

## MUST
- Derive the active `tenantId` exclusively from a verified server-side authentication context (e.g., signed JWT claim, verified session, or mTLS identity mapped on the server).
- Propagate `tenantId` explicitly through application context, async jobs, scheduled tasks and event envelopes (`CR-EDA-001`).
- Enforce tenant scoping at the data layer using defense in depth: explicit `tenant_id` columns on every tenant-owned table, indexed composite keys `(tenant_id, id)`, and database-level Row-Level Security (RLS) or isolated schemas/databases where supported.
- Namespace every shared infrastructure key by `tenantId`: caches (`{tenantId}:...`), object storage prefixes (`{tenantId}/...`), search/vector indices and rate-limit buckets.
- Fail closed: if `tenantId` is missing, null, blank or unverified, reject the operation immediately with an authorization error.
- Include automated cross-tenant isolation tests (Tenant A cannot read, mutate, delete or infer the existence of Tenant B's resources).

## MUST NOT
- Trust a `tenantId` supplied in a request body, query string, path parameter or unverified HTTP header to override the authenticated tenant context.
- Run unscoped queries (`findAll()`, raw SQL without tenant predicate, global cache lookups) on tenant-owned data.
- Leak tenant-specific details (existence of IDs, counts, error messages, stack traces) across tenant boundaries; return `404 Not Found` or `403 Forbidden` consistently.
- Share mutable in-memory state, singletons or connection session variables across requests without clearing tenant context in a `finally` block.

## Examples
**Compliant**
```sql
-- RLS enabled on table; app sets transaction-local tenant context
SET LOCAL app.current_tenant_id = :authenticatedTenantId;
SELECT id, status FROM invoices WHERE tenant_id = :authenticatedTenantId AND id = :id;
```
```text
cache key: "t_9a8b:invoice:inv_123"
object key: "t_9a8b/exports/2026-01/report.pdf"
```
**Violating**
```java
// Trusting tenantId from request payload
public Invoice getInvoice(String tenantIdFromQuery, UUID invoiceId) {
    return invoiceRepo.findById(invoiceId).orElseThrow(); // unscoped!
}
```

## How agents verify
- Check every repository/DAO query, migration, cache key, storage path and message consumer for explicit tenant scoping.
- Verify `tenantId` is sourced from the authenticated security principal, never from untrusted request parameters.
- Run cross-tenant negative integration tests before marking any data-access or API task done.

## Exceptions process
System-level global reference data (e.g., ISO currency codes) or platform-admin cross-tenant operations must be explicitly marked as non-tenant-scoped in `design.md`, protected by dedicated platform-admin RBAC roles, and audit-logged.
