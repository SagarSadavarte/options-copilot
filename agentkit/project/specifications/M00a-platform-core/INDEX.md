---
module: M00a-platform-core
owner: Sagar Sadavarte
lifecycle_status: Verified # Draft | In Review | Approved | Implementing | Verified | Closed
last_updated: 2026-12-18
---
# Module Spec Index: `M00a-platform-core`

## Summary

First of five sequential platform spec units (`M00a → M00b → M00c → M00d → M00e`). Establishes the production-grade hexagonal Python 3.12 backend skeleton (`bootstrap/` composition root, 10 `import-linter`/architecture contracts, synthetic market `xx` fitness test), market profile loader and `enabled`/`go_live`/`regulatory_mode` gate, canonical data models and ports, `MarketDataAdapter` (`us` facade + `ca`/`india` stubs), append-only point-in-time `shared.*` PostgreSQL 16 schema with 3-month-ahead partitions, `system.outbox_events` (`SKIP LOCKED` at-least-once relay), immutable `INSERT`-only `system.audit_log`, base `NOBYPASSRLS` DB roles, Redis cache/rate limiter, OpenTelemetry, and `/health/live`, `/health/ready`, `/api/v1/markets`, `/api/v1/markets/{code}` backed by OpenAPI v1.

## Specification Artifacts

| Artifact            | Path                                                  | Status    | Version | Approved By | Approved At |
| ------------------- | ----------------------------------------------------- | --------- | ------- | ----------- | ----------- |
| Requirements        | [`requirements.md`](./requirements.md)               | Approved | 0.2.4   | Sagar Sadavarte | 2026-12-18T14:00:46-05:00 |
| Design              | [`design.md`](./design.md)                           | Approved | 0.3.7   | Sagar Sadavarte | 2026-12-18T14:00:46-05:00 |
| Tasks               | [`tasks.md`](./tasks.md)                             | Approved | 0.1.4   | Sagar Sadavarte | 2026-12-18T14:00:46-05:00 |
| Verification Report | [`verification-report.md`](./verification-report.md) | Verified | 1.1.0   | Sagar Sadavarte | 2026-12-18T14:00:46-05:00 |

> **Approval History:** Baseline (`0.2.1` / `0.3.4` / `0.1.1`) and `M00a-R` (`0.2.2` / `0.3.5` / `0.1.2`) were **Approved by Sagar Sadavarte on `2026-12-17`** (`92d267d`). `M00a-R2` (`0.2.3` / `0.3.6` / `0.1.3`) was **Approved by Sagar Sadavarte on `2026-12-18`** (`d16c6b7`, verified at `efe0b66`). R2-REV revisions (`0.2.4` / `0.3.7` / `0.1.4`) were **Approved by Sagar Sadavarte on `2026-12-18T14:00:46-05:00`** for `T-035`.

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

- **Branch / PR(s):** `main`
- **Key Commits:** `534d1c2` (`T-001`–`T-025`), `8e79f4f` (`M00a-R` approved specs), `779c50e` (`[T-026]`), `0cdad62` (`[T-027]`), `92d267d` (`[T-028]`), `d16c6b7` (`M00a-R2` approved specs), `b6094d8` (`[T-029]`), `c52493a` (`[T-030]`), `95bc638` (`[T-031]`), `cbb0ed8` (`[T-032]`), `edff646` (`[T-033]`), `efe0b66` (`[T-034]`), `30a559c` (approved R2-REV specs), `062a660` (`[T-035]`)
- **Open Defects / Follow-ups:** None blocking. `T-034` and `T-035` are complete; the final 357-test suite passed, and the verified baseline is `062a660`.
