---
id: CR-API-001
title: API-First
severity: major
applies_to: [all-agents, apis]
---
# CR-API-001: API-First

## Statement
Define and review API contracts (OpenAPI for HTTP, AsyncAPI or a schema for messaging) in the design spec **before** implementing them. The contract is the source of truth.

## Rationale
Agreeing the contract first lets consumers and producers work in parallel, enables contract testing, and avoids leaking implementation details.

## MUST
- Sketch each endpoint in `design.md` (path, method, request/response schemas, errors, auth) and keep the full contract in the repo (e.g. `api/openapi.yaml`).
- Use consistent resource-oriented naming: plural nouns, kebab-case paths, camelCase JSON.
- Version APIs explicitly (`/v1/...` or a header) and evolve them without breaking clients.
- Return standard errors (RFC 9457 `application/problem+json`) with stable error codes.
- Support pagination, filtering and sorting on collection endpoints, with bounded page sizes.
- Require an idempotency key (`Idempotency-Key` header) on non-idempotent operations that clients may retry.
- Declare security schemes and the required scopes or capabilities per operation.
- Add contract tests that verify the implementation conforms to the spec.

## MUST NOT
- Implement endpoints that the contract does not contain.
- Return persistence entities directly. Use dedicated DTOs.
- Make breaking changes to a published version (removing or renaming fields, changing types or semantics).
- Use verbs in resource paths for CRUD (`/getUser`).

## Examples
**Compliant**
```yaml
/v1/plans/{planId}:
  get:
    security: [{ bearerAuth: [plans:read] }]
    responses:
      '200': { $ref: '#/components/responses/Plan' }
      '404': { $ref: '#/components/responses/Problem' }
```
**Violating**: A controller `POST /doPlanStuff` is added with no contract and returns a JPA entity.

## How agents verify
- Lint the contract with the linter command from `project.yaml` (e.g. Spectral), if defined.
- Run the contract tests. Diff the contract against the previous version to catch breaking changes.

## Exceptions process
Internal, non-exposed endpoints (health, metrics) follow platform conventions and don't need full contract review. A breaking change needs a new version and a deprecation plan recorded in an ADR.
