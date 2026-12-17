---
id: standard-rest-api
version: 1.0.0
applies_to: ["**/api/**", "**/openapi*.yaml", "**/openapi*.json"]
---
# REST API Standard

## Rules
1. MUST be OpenAPI-first: write and review the OpenAPI 3.1 spec before implementing, and generate server stubs and clients from it.
2. MUST name resources as plural kebab-case nouns: `/v1/invoices/{invoiceId}/line-items`. MUST NOT put verbs in paths. Model actions as sub-resources (`POST /v1/invoices/{id}/approvals`).
3. MUST use camelCase JSON fields, ISO-8601 UTC timestamps, and string UUIDs. Money is `{ "amount": "12.50", "currency": "EUR" }`.
4. MUST use HTTP semantics correctly: GET is safe, PUT and DELETE are idempotent, POST creates (201 + `Location`), PATCH uses JSON Merge Patch.
5. MUST version in the URL path by major version (`/v1`). Within a version, only additive changes are allowed. Deprecations MUST use `Deprecation` and `Sunset` headers.
6. MUST derive the tenant from the authenticated token, never from client-supplied body or query parameters.
7. MUST paginate collections with cursors: `?limit=50&cursor=...`, response `{ "data": [...], "page": { "nextCursor": "...", "limit": 50 } }`. Default limit 20, max limit 100.
8. Filtering MUST use explicit query params (`?status=OPEN&createdAfter=...`). Sorting MUST use `?sort=-createdAt,name`. Only allow-listed fields.
9. MUST return errors as RFC 9457 `application/problem+json` with `type`, `title`, `status`, `detail`, `instance`, plus `correlationId` and, for validation, `errors[]`.
10. MUST accept an `Idempotency-Key` header on non-idempotent POSTs that create side effects. Store the key with the response for ≥ 24h and replay it on duplicates. Reject a reused key with a different payload (422).
11. MUST support optimistic concurrency with `ETag` / `If-Match` on updates (412 on mismatch).
12. MUST propagate `X-Correlation-Id` (and W3C `traceparent`).
13. MUST use status codes consistently: 400 validation, 401 unauthenticated, 403 forbidden, 404 not found (also for other tenants' resources), 409 conflict, 422 semantic error, 429 rate limited.

## Examples
```http
# GOOD
POST /v1/invoices
Idempotency-Key: 7f9c...
201 Created
Location: /v1/invoices/0190a1b2-...

HTTP/1.1 422
Content-Type: application/problem+json
{"type":"https://errors.example.com/validation","title":"Validation failed","status":422,
 "detail":"amount must be positive","instance":"/v1/invoices","correlationId":"abc",
 "errors":[{"field":"amount","message":"must be positive"}]}

# BAD
POST /api/createInvoice?tenantId=123     -> 200 {"error":"bad"}
```

## Tooling
- Spectral lint on OpenAPI (custom ruleset). `openapi-diff` breaking-change check in CI.
- OpenAPI Generator. Contract tests (see `standard-testing.md`).
