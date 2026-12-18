---
module: M00a-platform-core
owner: Sagar Sadavarte
lifecycle_status: In Review # Draft | In Review | Approved | Implementing | Verified | Closed
last_updated: 2026-12-17
---
# Module Spec Index: `M00a-platform-core`

## Summary

First of five sequential platform spec units (`M00a → M00b → M00c → M00d → M00e`). Establishes the production-grade hexagonal Python 3.12 backend skeleton (`bootstrap/` composition root, 10 `import-linter`/architecture contracts, synthetic market `xx` fitness test), market profile loader and `enabled`/`go_live`/`regulatory_mode` gate, canonical data models and ports, `MarketDataAdapter` (`us` facade + `ca`/`india` stubs), append-only point-in-time `shared.*` PostgreSQL 16 schema with 3-month-ahead partitions, `system.outbox_events` (`SKIP LOCKED` at-least-once relay), immutable `INSERT`-only `system.audit_log`, base `NOBYPASSRLS` DB roles, Redis cache/rate limiter, OpenTelemetry, and `/health/live`, `/health/ready`, `/api/v1/markets`, `/api/v1/markets/{code}` backed by OpenAPI v1.

## Specification Artifacts

| Artifact            | Path                                    | Status    | Version | Approved By     | Approved At |
| ------------------- | --------------------------------------- | --------- | ------- | --------------- | ----------- |
| Requirements        | [`requirements.md`](./requirements.md) | In Review | 0.2.2   | —              | —          |
| Design              | [`design.md`](./design.md)             | In Review | 0.3.5   | —              | —          |
| Tasks               | [`tasks.md`](./tasks.md)               | In Review | 0.1.2   | —              | —          |
| Verification Report | `verification-report.md`              | Pending   | —      | —              | —          |

> **Prior Approved Baseline (`534d1c2`):** `requirements.md` `v0.2.1`, `design.md` `v0.3.4`, and `tasks.md` `v0.1.1` were all **Approved by Sagar Sadavarte on `2026-12-17`**. Current `In Review` revisions are the `M00a-R` formal review amendments awaiting human approval.

## Related ADRs

| ADR                                                                 | Title                                                                   | Status   |
| ------------------------------------------------------------------- | ----------------------------------------------------------------------- | -------- |
| [ADR-001](../../adr/ADR-001-market-agnostic-core.md)                 | Market-Agnostic Core with Configurable Market Adapters                  | Accepted |
| [ADR-002](../../adr/ADR-002-stack-pricing-and-standard-overrides.md) | Production Stack, American Pricing Library, and Core Standard Overrides | Accepted |
| [ADR-003](../../adr/ADR-003-us-market-data-vendor.md)                | US Market Data Integration Pattern (First Release)                      | Accepted |
| [ADR-004](../../adr/ADR-004-legacy-prototype-reuse.md)               | Legacy Prototype Reuse and Known-Issues Disposition                     | Accepted |
| [ADR-005](../../adr/ADR-005-production-grade-from-day-one.md)        | Production-Grade from Day One                                           | Accepted |
| [ADR-008](../../adr/ADR-008-us-vendor-contract.md)                   | US Vendor Contract Selection                                            | Proposed |

## Dependencies

- **Upstream modules:** None (foundational module)
- **Downstream modules:** `M00b-identity-tenancy`, `M00c-pricing`, `M00d-ai-compliance`, `M00e-infra-ci-shell`, `M01`–`M05`

## Delivery & Closure Links

- **Branch / PR(s):** `main` (local, unpushed ahead of `origin/main` from `T-014`–`T-025`)
- **Key Commits:** Baseline `534d1c2` (`T-001`–`T-025` complete, 306/306 tests passing)
- **Open Defects / Follow-ups:** `M00a-R` review tasks `T-026`–`T-028` (`V-01`, `V-02`, `V-03`, `B-01`–`B-04`, `D-01`–`D-03`, `OP-01`)
