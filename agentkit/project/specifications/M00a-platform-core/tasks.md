---
status: Approved # Draft | In Review | Approved (Human only)
module: M00a-platform-core
owner: Sagar Sadavarte
version: 0.1.4
requirements_version: 0.2.4
design_version: 0.3.7
approved_by: "Sagar Sadavarte"
approved_at: "2026-12-18T14:00:46-05:00"
---
# Tasks: `M00a-platform-core`

> Execute **one task at a time** following `agentkit/core/workflows/04-implement.md` (Red → Green → Refactor, one atomic Conventional Commit per task referencing `[T-xxx]` per `CR-GIT-001`). **Hard gate (`CR-SDD-001`):** Do not write any production code for a revision until [`requirements.md`](./requirements.md) (`0.2.3`), [`design.md`](./design.md) (`0.3.6`), and this `tasks.md` (`0.1.3`) **all** have `status: Approved` set by a human. *(Prior baseline `T-001`–`T-025` was completed against approved `0.2.1` / `0.3.4` / `0.1.1` at commit `534d1c2`.)*

> **Implementation Notes:**
>
> 1. `MarketSummary.allowed_features` maps from `compliance_profile.allowed_features` and `data_delay_mode` maps from `data_delay_policy.mode` in `agentkit/project/config/markets/*.yaml`.
> 2. Every task obeys `standard-testing.md` Rule 12: **zero `time.sleep` in tests**; use injected `Clock` / `jitter_fn` and `testcontainers` PostgreSQL 16 + Redis (never SQLite).

## Task Summary Table

| ID         | Status | Title                                                                                   | Links (`REQ` / `AC`)                                                                            | Depends On                                                                  | Commit       |
| ---------- | ------ | --------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- | ------------ |
| `T-001`  | [x]    | Backend `pyproject.toml`, skeleton, `import-linter` 1–8 & `backend-ci.yml`       | `REQ-001`, `REQ-002`, `REQ-020`, `AC-001`, `AC-016`                                       | —                                                                          | `[T-001]`  |
| `T-002`  | [x]    | Architecture boundary negative tests & AST contract #9                                  | `REQ-002`, `AC-002`                                                                             | `T-001`                                                                   | `[T-002]`  |
| `T-003`  | [x]    | Core errors, canonical enums & immutable canonical models                               | `REQ-007`, `AC-007`                                                                             | `T-001`                                                                   | `[T-003]`  |
| `T-004`  | [x]    | Core async `Protocol` port interfaces                                                 | `REQ-008`, `AC-007`                                                                             | `T-003`                                                                   | `[T-004]`  |
| `T-005`  | [x]    | `MarketProfile` model & startup loader (valid + invalid)                              | `REQ-004`, `REQ-005`, `AC-004`, `AC-005`                                                    | `T-003`                                                                   | `[T-005]`  |
| `T-006`  | [x]    | Market visibility gate (`enabled`/`go_live`/`APP_ENV`) & `SystemClock`          | `REQ-006`, `REQ-008`, `AC-006`                                                                | `T-004`, `T-005`                                                        | `[T-006]`  |
| `T-007`  | [x]    | Market adapters (`us` split-vendor facade + `ca`/`india` stubs)                   | `REQ-001`, `REQ-009`, `AC-001`, `AC-007`                                                    | `T-004`                                                                   | `[T-007]`  |
| `T-007b` | [x]    | Basic synthetic market `xx` test (loader + in-memory adapter)                         | `REQ-003`, `AC-003`                                                                             | `T-005`, `T-006`, `T-007`                                             | `[T-007b]` |
| `T-008`  | [x]    | Async Alembic `env.py`, `testcontainers` fixture & `0001_schemas_and_roles`       | `REQ-010`, `REQ-018`, `AC-012`                                                                | `T-001`                                                                   | `[T-008]`  |
| `T-009`  | [x]    | Migrations `0002_shared_canonical_tables` & `0003_system_outbox_dedupe_audit`       | `REQ-010`, `REQ-012`, `REQ-013`, `REQ-014`, `REQ-015`                                     | `T-008`                                                                   | `[T-009]`  |
| `T-010`  | [x]    | Migrations `0004_lifecycle_triggers_and_partitions` & `0005_grants_and_permissions` | `REQ-012`, `REQ-015`, `REQ-018`, `REQ-019`                                                  | `T-009`                                                                   | `[T-010]`  |
| `T-011`  | [x]    | Member-login grants, ownership & `ALTER DEFAULT PRIVILEGES` tests                     | `REQ-018`, `AC-012`                                                                             | `T-010`                                                                   | `[T-011]`  |
| `T-012`  | [x]    | PIT immutability, unique keys & lifecycle trigger tests                                 | `REQ-010`, `REQ-012`, `AC-009`                                                                | `T-010`                                                                   | `[T-012]`  |
| `T-013`  | [x]    | Async SQLAlchemy engine, UoW & `PostgresMarketDataRepository` (`DISTINCT ON`)       | `REQ-010`, `REQ-011`, `AC-008`                                                                | `T-004`, `T-010`                                                        | `[T-013]`  |
| `T-014`  | [x]    | `PostgresAuditLogRepository` & `PostgresOutboxRepository.add` (no `RETURNING`)    | `REQ-013`, `REQ-015`, `REQ-018`, `AC-010`, `AC-012`                                       | `T-013`                                                                   | `[T-014]`  |
| `T-015`  | [x]    | Outbox relay claim/mark (`SKIP LOCKED`, `SET LOCAL`) & `DedupeRepository`         | `REQ-014`, `AC-011`                                                                             | `T-014`                                                                   | `[T-015]`  |
| `T-016`  | [x]    | `OutboxRelayService` (backoff, timeout, DLQ + audit, crash recovery)                  | `REQ-014`, `AC-011`                                                                             | `T-015`                                                                   | `[T-016]`  |
| `T-017`  | [x]    | `PostgresPartitionMaintainer` & `PartitionMaintenanceUseCase`                       | `REQ-019`, `AC-015`                                                                             | `T-013`                                                                   | `[T-017]`  |
| `T-018`  | [x]    | `RedisCache` & `RedisRateLimiter` (`PTTL` + injected `Clock`)                   | `REQ-016`, `AC-013`                                                                             | `T-004`, `T-008`                                                        | `[T-018]`  |
| `T-019`  | [x]    | OpenTelemetry setup & structured JSON logging with redaction                            | `REQ-017`, `AC-014`                                                                             | `T-001`                                                                   | `[T-019]`  |
| `T-020`  | [x]    | OpenAPI v1 contract (`contracts/openapi-v1.yaml`) & API Pydantic DTOs                 | `REQ-017`, `AC-014`                                                                             | `T-001`                                                                   | `[T-020]`  |
| `T-021`  | [x]    | `ListMarketsUseCase`, `GetMarketUseCase` & `ReadinessCheckUseCase`                | `REQ-006`, `REQ-017`, `REQ-019`, `AC-006`, `AC-014`                                       | `T-004`, `T-006`, `T-017`                                             | `[T-021]`  |
| `T-022`  | [x]    | FastAPI routers (`routes_health`, `routes_markets`) & `dependencies.py`           | `REQ-006`, `REQ-017`, `AC-006`, `AC-014`                                                    | `T-020`, `T-021`                                                        | `[T-022]`  |
| `T-023`  | [x]    | Bootstrap composition root (`settings`, `container`, entrypoints)                   | `REQ-004`, `REQ-005`, `REQ-014`, `REQ-017`, `REQ-019`, `AC-004`, `AC-005`, `AC-011` | `T-006`, `T-007`, `T-016`, `T-017`, `T-018`, `T-019`, `T-022` | `[T-023]`  |
| `T-024`  | [x]    | Integration & contract tests: markets API, health API & OpenAPI v1                      | `REQ-006`, `REQ-017`, `REQ-019`, `AC-006`, `AC-014`                                       | `T-023`                                                                   | `[T-024]`  |
| `T-025`  | [x]    | Full synthetic market `xx` fitness test (contract #10) & quality gate                 | `REQ-002`, `REQ-003`, `AC-003`                                                                | `T-007b`, `T-023`, `T-024`                                            | `[T-025]`  |
| `T-026`  | [x]    | M00a-R: Millisecond timeouts, `market_code` `^[a-z]{2,4}$` & OpenAPI `422` DTO    | `REQ-006`, `REQ-007`, `AC-006`, `AC-011`, `AC-014` (`B-01`, `B-04`, `V-02`)         | `T-025`                                                                   | `[T-026]`  |
| `T-027`  | [x]    | M00a-R: OTel runtime wiring, `sync_engine`, metrics hooks & readiness/cleanup         | `REQ-017`, `AC-014` (`V-01`, `B-02`, `B-03`, `OP-01`)                                   | `T-026`                                                                   | `[T-027]`  |
| `T-028`  | [x]    | M00a-R: Full regression, `verification-report.md` & `INDEX.md` sync                 | `AC-001`–`AC-016` (`D-01`, `D-02`)                                                         | `T-027`                                                                   | `[T-028]`  |
| `T-029`  | [x]    | M00a-R2: Outbox reliability (lease-based claim, `F1/F2/F8/F10` & `0006` lease DDL)  | `AC-017`, `AC-018`, `AC-024`, `AC-026` (`F1`, `F2`, `F8`, `F10`)                    | `T-028`                                                                   | `[T-029]`  |
| `T-030`  | [x]    | M00a-R2: Historical partitions (`ensure_partition_range` & backfill tests, `F3`)    | `AC-019` (`F3`)                                                                                 | `T-029`                                                                   | `[T-030]`  |
| `T-031`  | [x]    | M00a-R2: Lifecycle PIT reconstruction & UTC/cutoff validation (`F4`)                  | `AC-020` (`F4`)                                                                                 | `T-029`                                                                   | `[T-031]`  |
| `T-032`  | [x]    | M00a-R2: Corporate action revisions (stable key & cancellation, `F5`)                 | `AC-021` (`F5`)                                                                                 | `T-031`                                                                   | `[T-032]`  |
| `T-033`  | [x]    | M00a-R2: Database security (grants, default privs & `SECURITY DEFINER`, `F6/F7/F9`) | `AC-022`, `AC-023`, `AC-025` (`F6`, `F7`, `F9`)                                         | `T-029`                                                                   | `[T-033]`  |
| `T-034`  | [x]    | M00a-R2: Final verification (`verification-report.md` & `INDEX.md` sync)            | `AC-001`–`AC-026`                                                                              | `T-030`, `T-032`, `T-033`                                             | `[T-034]`  |
| `T-035`  | [x]    | R2-REV: Expired-lease fence, pre-publish lease margin & snapshot timestamp guard    | `AC-027`, `AC-028` (`R2-REV-01`–`R2-REV-03`)                                                   | `T-034`                                                                   | `[T-035]`  |

---

## Detailed Task Specifications

### `T-001`: Backend `pyproject.toml`, skeleton, `import-linter` 1–8 & `backend-ci.yml`

- **Status:** `[x]`
- **Links:** `REQ-001`, `REQ-002`, `REQ-020`, `AC-001`, `AC-016`
- **Depends On:** None
- **Scope (Files / Components):**
  - `backend/pyproject.toml` (Python `>=3.12,<3.13`; strictly the dependencies in `design.md` §14; `ruff`, `mypy` with strict config on `options_copilot.core`, `pytest` / `pytest-asyncio` / `pytest-cov`, and `[tool.importlinter]` contracts 1–8 per `layers-and-dependency-rules.md`)
  - `backend/src/options_copilot/` empty package `__init__.py` tree per `design.md` §3 (`bootstrap/`, `core/{canonical,ports,config,pricing}/`, `engines/`, `compliance/`, `ai/`, `adapters/{markets/{us,ca,india},persistence,cache,messaging,observability}/`, `application/`, `api/`)
  - `backend/tests/{__init__.py,architecture/__init__.py,unit/__init__.py,integration/__init__.py,contract/__init__.py}`
  - `backend/tests/architecture/test_import_boundaries.py`
  - `.github/workflows/backend-ci.yml` (minimal GitHub Actions workflow on `push`/`pull_request` touching `backend/**` or `contracts/**` running `lint-imports`, `ruff check`, `ruff format --check`, `mypy --strict src/options_copilot/core`, and `pytest` with `testcontainers` on `ubuntu-latest`; full CI/SonarQube stays in `M00e`)
  - `agentkit/project/project.yaml` (replace `TODO` placeholders under `commands:` with `uv --directory backend` backend commands; note `frontend/` commands are appended in `M00e`)
- **Test-First Plan (Red):**
  - Create `backend/tests/architecture/test_import_boundaries.py` asserting all required packages exist and are importable, `adapters/markets/india` exists (not `in`), and `lint-imports` exits `0`.
  - Run `uv --directory backend run pytest tests/architecture/test_import_boundaries.py` and verify failure before creating the package tree and `[tool.importlinter]` contracts.
- **Implementation Notes (Green / Refactor):**
  - Configure all 8 `import-linter` contracts exactly matching [layers-and-dependency-rules.md](../../architecture/layers-and-dependency-rules.md) (including contract #5 forbidding `legacy` and contract #8 restricting `options_copilot.adapters` imports to `bootstrap`).
  - Keep `uv.lock` synced via `uv --directory backend sync`.
  - Do **not** add any dependency outside `design.md` §14 (`CR-DEP-001`).
- **Definition of Done:**
  - [X] Failing test written first and verified red.
  - [X] `uv --directory backend run lint-imports` exits `0` across contracts 1–8.
  - [X] `pytest tests/architecture/test_import_boundaries.py`, `ruff check`, `ruff format --check`, and `mypy --strict src/options_copilot/core` pass with zero errors.
  - [X] `.github/workflows/backend-ci.yml` exists, is valid YAML, and runs `lint-imports`, `ruff`, `mypy`, and `pytest` (with `testcontainers`).
  - [X] `.\agentkit\core\scripts\validate.ps1` passes after updating `project.yaml` *(0 errors on repo files; 6 false positives inside gitignored `backend/.venv/` because core `validate.ps1` `$excludedDirs` omits `.venv`)*.
  - [X] Committed as `chore(backend): scaffold package skeleton and import-linter contracts [T-001]`.

### `T-002`: Architecture boundary negative tests & AST contract #9

- **Status:** `[x]`
- **Links:** `REQ-002`, `AC-002`
- **Depends On:** `T-001`
- **Scope (Files / Components):**
  - `backend/tests/architecture/test_import_boundaries.py`
- **Test-First Plan (Red):**
  - Add negative tests verifying:
    1. A temporary file in `core/` importing `fastapi` fails `lint-imports` with non-zero exit code identifying contract #1.
    2. A temporary file in `api/` importing `options_copilot.adapters` fails `lint-imports` with non-zero exit code identifying contract #8.
    3. A temporary file in `core/` (and `engines/`, `compliance/`, `ai/`) containing `if market_code == "us":` (or `"ca"` / `"in"`) fails contract #9 AST check.
    4. Clean skeleton passes contract #9.
  - Run `uv --directory backend run pytest tests/architecture/test_import_boundaries.py` and verify failure before implementing the AST contract #9 helper and subprocess assertions.
- **Implementation Notes (Green / Refactor):**
  - Use `try/finally` (or pytest fixture teardown) so temporary violating files inside `backend/src/options_copilot/` are **always** removed even on failure, leaving `git status` clean.
  - Parse Python files with `ast.parse` checking `ast.Compare` / `ast.Constant` for market-code literals `"us"`, `"ca"`, `"in"` against `market_code` comparisons in `core/`, `engines/`, `compliance/`, and `ai/`.
- **Definition of Done:**
  - [X] Negative tests written first and verified red.
  - [X] All contract #1, #8, #9 negative checks and positive pass run green; zero leftover temp files *(plus contract #7b adapter → application negative check)*.
  - [X] `ruff` clean.
  - [X] Committed as `test(architecture): add boundary violation and AST contract 9 tests [T-002]`.

### `T-003`: Core errors, canonical enums & immutable canonical models

- **Status:** `[x]`
- **Links:** `REQ-007`, `AC-007` (canonical models)
- **Depends On:** `T-001`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/core/errors.py` (`MarketProfileValidationError`, `MarketUnavailableError`, etc.)
  - `backend/src/options_copilot/core/canonical/enums.py` (`OptionType`, `ExerciseStyle`, `SettlementType`, `SettlementTiming`, `IvStatus`, `UnderlyingStatus`, `EventStatus`, `DividendStatus`, plus `InstrumentClass`, `CorporateEventType`, `EventTiming`, `DividendType`, `DayCountConvention`, `ContractStatus`, `OutboxStatus`, `RegulatoryMode`, `DataDelayMode`)
  - `backend/src/options_copilot/core/canonical/models.py` (`Underlying`, `UnderlyingBar`, `OptionContract`, `ChainSnapshot`, `CorporateAction`, `CorporateEvent`, `Dividend`, `RiskFreeRatePoint`, `OutboxEvent`, `AuditEntry`)
  - `backend/tests/unit/test_canonical_models.py`
- **Test-First Plan (Red):**
  - Write unit tests asserting:
    - All dataclasses are `frozen=True` (assigning an attribute raises `FrozenInstanceError`).
    - All enum values match the DDL `CHECK` constraints in `design.md` §8 (e.g., `IvStatus`: `PENDING`, `VALID`, `INVALID`, `BELOW_INTRINSIC`, `NO_CONVERGENCE`; `OptionType`: `call`/`put`; `EventStatus`: `scheduled`/`confirmed`/`cancelled`; `DividendStatus`: `declared`/`cancelled`).
    - Naive (non-timezone-aware) `datetime` passed for `known_at_ts_utc`, `as_of_ts_utc`, `occurred_at_utc`, `timestamp_utc` is rejected with `ValueError`.
    - `Underlying` exposes survivorship fields (`status`, `effective_start_date`, `effective_end_date`, `predecessor_id`, `known_at_ts_utc`).
    - Zero vendor-specific field names or framework imports exist.
  - Run `uv --directory backend run pytest tests/unit/test_canonical_models.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Use stdlib `dataclasses` (`frozen=True, slots=True`), `enum.StrEnum`, `decimal.Decimal` for prices/strikes/rates/amounts/Greeks, `datetime`/`date`, and `uuid.UUID`.
  - Keep `core/` 100% free of third-party frameworks (no `pydantic`, `fastapi`, `sqlalchemy`).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] All unit tests pass; `mypy --strict src/options_copilot/core`, `ruff`, and `lint-imports` pass.
  - [X] `core/` line coverage `>= 90%`.
  - [X] Committed as `feat(core): add canonical enums, models, and domain errors [T-003]`.

### `T-004`: Core async `Protocol` port interfaces

- **Status:** `[x]`
- **Links:** `REQ-008`, `AC-007` (port contracts)
- **Depends On:** `T-003`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/core/ports/clock.py` (`Clock`)
  - `backend/src/options_copilot/core/ports/cache.py` (`CachePort`, `RateLimiterPort`)
  - `backend/src/options_copilot/core/ports/market_data.py` (`MarketDataAdapter`)
  - `backend/src/options_copilot/core/ports/persistence.py` (`MarketDataRepository`, `OutboxRepository`, `AuditLogRepository`, `DedupeRepository`, `PartitionMaintainer`, `UnitOfWork`)
  - `backend/src/options_copilot/core/ports/messaging.py` (`EventPublisher`)
  - `backend/tests/unit/test_ports_contracts.py`
- **Test-First Plan (Red):**
  - Write unit tests verifying:
    - Every port is a `typing.Protocol`.
    - All I/O methods on `CachePort`, `RateLimiterPort`, `MarketDataAdapter`, `MarketDataRepository`, `OutboxRepository`, `AuditLogRepository`, `DedupeRepository`, `PartitionMaintainer`, `UnitOfWork`, and `EventPublisher` are coroutine functions (`inspect.iscoroutinefunction`).
    - `MarketDataAdapter` has explicit `get_latest_chain` (no `cutoff`) and every historical method (`get_history`, `get_underlying_history`, `get_calendar`, `get_risk_free_curve`, `get_corporate_events`, `get_corporate_actions`, `get_dividends`) includes `cutoff: datetime`.
    - Minimal in-memory fakes conform to the protocols under `mypy --strict`.
  - Run `pytest tests/unit/test_ports_contracts.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Match exact signatures in `design.md` §4 verbatim.
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] `pytest tests/unit/test_ports_contracts.py`, `mypy --strict src/options_copilot/core`, `ruff`, and `lint-imports` pass.
  - [X] Committed as `feat(core): define async Protocol port interfaces [T-004]`.

### `T-005`: `MarketProfile` model & startup loader (valid + invalid)

- **Status:** `[x]`
- **Links:** `REQ-004`, `REQ-005`, `AC-004`, `AC-005`
- **Depends On:** `T-003`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/core/config/market_profile.py` (immutable `MarketProfile` & nested typed dataclasses, `MarketProfileRegistry`)
  - `backend/src/options_copilot/core/config/loader.py` (`MarketProfileLoader`)
  - `backend/tests/unit/test_market_profile_loader.py`
- **Test-First Plan (Red):**
  - Write unit tests covering `AC-004` and `AC-005`:
    - Loading the real `agentkit/project/config/markets/` directory succeeds (ignoring `fixtures/`), returning `us` (`profile_version="0.1.0"`, `enabled=True`, `go_live=False`, `regulatory_mode=RegulatoryMode.EDUCATION_ONLY`), `ca`, and `in`.
    - Invalid schema (missing required field) raises `MarketProfileValidationError` naming file and field.
    - `bad.yaml` with `market_code: other` raises `MarketProfileValidationError`.
    - Invalid regex in `compliance_profile.rules` or `ticker_format.underlying_pattern` raises `MarketProfileValidationError`.
    - `enabled: false` + `go_live: true` raises `MarketProfileValidationError`.
    - `enabled: true` + `go_live: true` with `TODO-legal` anywhere inside `compliance_profile` raises `MarketProfileValidationError`.
    - `enabled: true` + `go_live: true` with `legal_review_status != "approved"` raises `MarketProfileValidationError`.
    - `enabled: true` + `go_live: true` with `legal_review_status == "approved"` and zero `TODO-legal` succeeds.
    - Error messages contain zero secrets/raw file dumps.
  - Run `pytest tests/unit/test_market_profile_loader.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Follow `design.md` §6 flowchart. Validate YAML against `agentkit/project/config/markets/market-profile.schema.json` using `jsonschema` (`Draft202012Validator`) and `pyyaml` (`yaml.safe_load`).
  - Recursively scan `compliance_profile` strings for `TODO-legal` when `go_live` is `True`.
  - Keep `MarketProfile` frozen/immutable (use `MappingProxyType` or `tuple` for mappings/lists).
  - Do not hardcode `"us"`/`"ca"`/`"in"` literals inside `core/config/` (contract #9).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] All tests pass; `mypy --strict src/options_copilot/core`, `ruff`, and `lint-imports` + contract #9 pass.
  - [X] Committed as `feat(core): add MarketProfile model and validating startup loader [T-005]`.

### `T-006`: Market visibility gate (`enabled`/`go_live`/`APP_ENV`) & `SystemClock`

- **Status:** `[x]`
- **Links:** `REQ-006`, `REQ-008`, `AC-006` (unit)
- **Depends On:** `T-004`, `T-005`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/core/config/gate.py` (`MarketGate`)
  - `backend/src/options_copilot/adapters/clock.py` (`SystemClock`)
  - `backend/tests/unit/test_market_gate.py`
- **Test-First Plan (Red):**
  - Write unit tests asserting:
    - In `APP_ENV=dev`, `list_visible()` includes `enabled=True, go_live=False` and omits `enabled=False`.
    - In `APP_ENV=prod`, `list_visible()` includes only `enabled=True, go_live=True` (returns empty list when none are live).
    - `require_visible(code)` raises `MarketUnavailableError` with identical message/code for unknown, disabled, and (in `prod`) non-live markets.
    - `SystemClock.now_utc()` returns a timezone-aware UTC `datetime` and `today_utc()` returns a `date`.
  - Run `pytest tests/unit/test_market_gate.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Follow `design.md` §6 runtime gate flowchart. Never distinguish between "unknown", "disabled", and "not live" in `MarketUnavailableError`.
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] All tests pass; `mypy --strict src/options_copilot/core`, `ruff`, and `lint-imports` pass.
  - [X] Committed as `feat(core): add market visibility gate and SystemClock adapter [T-006]`.

### `T-007`: Market adapters (`us` split-vendor facade + `ca`/`india` stubs)

- **Status:** `[x]`
- **Links:** `REQ-001`, `REQ-009`, `AC-001`, `AC-007`
- **Depends On:** `T-004`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/markets/us/adapter.py` (`UsMarketDataAdapter` facade + injected sub-client protocols for primary/historical/corporate-events per `ADR-003`)
  - `backend/src/options_copilot/adapters/markets/us/fixtures.py` (in-memory/recorded fixture sub-client with raw vendor keys such as `O:` prefix)
  - `backend/src/options_copilot/adapters/markets/ca/adapter.py` (`CaMarketDataAdapter`)
  - `backend/src/options_copilot/adapters/markets/india/adapter.py` (`IndiaMarketDataAdapter`, `market_code == "in"`)
  - `backend/tests/unit/test_market_adapters.py`
- **Test-First Plan (Red):**
  - Write unit tests verifying `AC-007`:
    - `UsMarketDataAdapter.market_code == "us"`; `get_latest_chain` and historical methods delegate to injected sub-clients and return canonical models with no raw vendor prefixes (`O:`, `CE`/`PE`).
    - Historical methods filter out revisions with `known_at_ts_utc > cutoff`.
    - `CaMarketDataAdapter.market_code == "ca"` and `IndiaMarketDataAdapter.market_code == "in"`; calling `get_latest_chain` and every historical method on either stub raises `NotImplementedError`.
  - Run `pytest tests/unit/test_market_adapters.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - No live/network vendor calls (blocked on `ADR-008`, `NG-05`).
  - Ensure `us/`, `ca/`, and `india/` never import each other (contract #6).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] `pytest tests/unit/test_market_adapters.py`, `ruff`, and `lint-imports` pass.
  - [X] Committed as `feat(adapters): add US facade adapter and CA/India stubs [T-007]`.

### `T-007b`: Basic synthetic market `xx` test (loader + in-memory adapter)

- **Status:** `[x]`
- **Links:** `REQ-003`, `AC-003` (early unit-level fitness check; extended via `bootstrap/` in `T-025`)
- **Depends On:** `T-005`, `T-006`, `T-007`
- **Scope (Files / Components):**
  - `backend/tests/architecture/test_synthetic_market_xx.py`
- **Test-First Plan (Red):**
  - Write a test creating a schema-valid `xx.yaml` (`market_code: xx`, `enabled: true`, `go_live: false`) in `tmp_path` and an in-memory `MarketDataAdapter` stub (`market_code == "xx"`).
  - Assert `MarketProfileLoader` loads `xx`, `MarketProfileRegistry` and `MarketGate` (in `dev`) expose it (and `prod` hides it), and `get_latest_chain` / `get_history` return canonical `ChainSnapshot` instances with zero edits to `core/`, `engines/`, `compliance/`, `ai/`, `application/`, or `api/`.
  - Run `pytest tests/architecture/test_synthetic_market_xx.py` and verify any gap in loader/gate/protocol is caught (red → green).
- **Implementation Notes (Green / Refactor):**
  - Keep this test fast and container-free (no `bootstrap/` or DB/Redis yet). `T-025` extends `test_synthetic_market_xx.py` to wire `xx` through `bootstrap/container.py`.
- **Definition of Done:**
  - [X] `pytest tests/architecture/test_synthetic_market_xx.py` passes with zero core/app/api edits.
  - [X] `ruff` and contract #9 pass.
  - [X] Committed as `test(architecture): add basic synthetic market xx loader/adapter test [T-007b]`.

### `T-008`: Async Alembic `env.py`, `testcontainers` fixture & `0001_schemas_and_roles`

- **Status:** `[x]`
- **Links:** `REQ-010`, `REQ-018`, `AC-012` (roles foundation)
- **Depends On:** `T-001`
- **Scope (Files / Components):**
  - `backend/alembic.ini`
  - `backend/migrations/script.py.mako`
  - `backend/migrations/env.py` (async `async_engine_from_config` + `connection.run_sync`; executes `SET ROLE app_schema_owner` when `app_schema_owner` exists so `0002`+ objects are owned by `app_schema_owner`; **if the current revision is `>= 0001` and `app_schema_owner` does not exist, fail immediately** with an explicit `RuntimeError` instead of silently continuing as migrator)
  - `backend/migrations/versions/0001_schemas_and_roles.py`
  - `backend/tests/integration/conftest.py` (`testcontainers` `postgres:16` + `redis:7` fixtures, Alembic runner helper, member `LOGIN INHERIT` role provisioning helper for `app_api`, `app_worker`, `app_relay` using generated test credentials — never hardcoded)
  - `backend/tests/integration/test_migrations.py`
- **Test-First Plan (Red):**
  - Write integration test in `backend/tests/integration/test_migrations.py` running `alembic upgrade 0001` against `testcontainers` Postgres 16 and asserting: `shared` and `system` schemas exist and are owned by `app_schema_owner`; `app_schema_owner` (`NOLOGIN NOINHERIT NOBYPASSRLS`), `app_api`, `app_worker`, `app_relay` (`NOLOGIN INHERIT NOBYPASSRLS`) exist; `PUBLIC` has no privileges on `public`/`shared`/`system`; `0001` is idempotent on re-check; zero passwords in SQL.
  - Also add a negative test in `test_migrations.py` asserting that if `alembic_version` is `>= 0001` while `app_schema_owner` is missing (e.g., mocked/dropped on a scratch DB), `env.py` raises `RuntimeError` and aborts instead of silently skipping `SET ROLE app_schema_owner`.
  - Run `pytest tests/integration/test_migrations.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Match exact DDL in `design.md` §8 (`0001_schemas_and_roles.py`), including the `ALTER ROLE app_relay SET ...` reference defaults.
  - In `conftest.py`, generate random per-session passwords with `secrets.token_urlsafe(18)` for test `LOGIN INHERIT` roles (`svc_api_login`, `svc_worker_login`, `svc_relay_login`) to comply with `CR-SEC-002`.
- **Definition of Done:**
  - [X] Failing test written first and verified red.
  - [X] `pytest tests/integration/test_migrations.py` passes against real PostgreSQL 16.
  - [X] `ruff` clean and `validate.ps1` secret scan passes *(0 repo findings; same 6 false positives inside gitignored `backend/.venv/`)*.
  - [X] Committed as `feat(db): add async Alembic setup and 0001 schemas/roles migration [T-008]`.

### `T-009`: Migrations `0002_shared_canonical_tables` & `0003_system_outbox_dedupe_audit`

- **Status:** `[x]`
- **Links:** `REQ-010`, `REQ-012`, `REQ-013`, `REQ-014`, `REQ-015`
- **Depends On:** `T-008`
- **Scope (Files / Components):**
  - `backend/migrations/versions/0002_shared_canonical_tables.py`
  - `backend/migrations/versions/0003_system_outbox_dedupe_audit.py`
  - `backend/tests/integration/test_migrations.py`
- **Test-First Plan (Red):**
  - Extend `test_migrations.py` to run `alembic upgrade 0003` and assert all 9 `shared.*` tables (2 reference, 2 lifecycle history, 5 PIT) and 3 `system.*` tables (`outbox_events`, `processed_events`, `audit_log`) exist, `shared.chain_snapshots` and `system.audit_log` are partitioned (`relkind = 'p'`), all 5 PIT tables have non-null `TIMESTAMPTZ` `known_at_ts_utc`, drift-free keys exist (`fiscal_period` on `corporate_events`, `declaration_id` on `dividends`), and expected indexes (`idx_chain_snapshots_*`, `idx_outbox_pending_poll`, `idx_audit_log_feature_version`) exist.
  - Run `pytest tests/integration/test_migrations.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Match exact DDL in `design.md` §8 (`0002` and `0003`), including clean `downgrade()` paths.
  - Ensure `migrations/env.py` executes `SET ROLE app_schema_owner` before `0002` runs (grant `app_schema_owner` membership to the migrator role in `0001` or `conftest` as needed — verify without widening `app_api`/`app_worker`/`app_relay`).
- **Definition of Done:**
  - [X] Failing test written first and verified red.
  - [X] `pytest tests/integration/test_migrations.py` passes (including `upgrade` → verify).
  - [X] `ruff` clean.
  - [X] Committed as `feat(db): add 0002 shared canonical and 0003 system tables migrations [T-009]`.

### `T-010`: Migrations `0004_lifecycle_triggers_and_partitions` & `0005_grants_and_permissions`

- **Status:** `[x]`
- **Links:** `REQ-012`, `REQ-015`, `REQ-018`, `REQ-019`
- **Depends On:** `T-009`
- **Scope (Files / Components):**
  - `backend/migrations/versions/0004_lifecycle_triggers_and_partitions.py`
  - `backend/migrations/versions/0005_grants_and_permissions.py`
  - `backend/tests/integration/test_migrations.py`
- **Test-First Plan (Red):**
  - Extend `test_migrations.py` to run `alembic upgrade head` and assert:
    - Triggers `underlyings_lifecycle_audit` and `option_contracts_lifecycle_audit` exist.
    - Functions `shared.trg_underlyings_lifecycle`, `shared.trg_option_contracts_lifecycle`, and `system.ensure_monthly_partitions` exist with `SECURITY DEFINER` and `proconfig` starting with `search_path=pg_catalog, ...`.
    - `pgcrypto` extension is **not** installed.
    - Initial monthly partitions (current + 3 months ahead = 4 partitions) exist for both `shared.chain_snapshots` and `system.audit_log`.
  - Run `pytest tests/integration/test_migrations.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Match exact DDL in `design.md` §8 (`0004` and `0005`).
- **Definition of Done:**
  - [X] Failing test written first and verified red.
  - [X] `alembic upgrade head` and `pytest tests/integration/test_migrations.py` pass cleanly.
  - [X] `ruff` clean.
  - [X] Committed as `feat(db): add 0004 triggers/partitions and 0005 grants migrations [T-010]`.

### `T-011`: Member-login grants, ownership & `ALTER DEFAULT PRIVILEGES` tests

- **Status:** `[x]`
- **Links:** `REQ-018`, `AC-012` (member-login grants & ownership)
- **Depends On:** `T-010`
- **Scope (Files / Components):**
  - `backend/tests/integration/test_member_login_grants.py`
- **Test-First Plan (Red):**
  - Write integration tests connecting **directly as member `LOGIN INHERIT` roles** (`svc_api_login`, `svc_worker_login`, `svc_relay_login` — **never** `SET ROLE`) asserting:
    - `app_api`, `app_worker`, `app_relay` all have `rolbypassrls = false`.
    - `svc_relay_login` is denied `USAGE`/`SELECT` on `shared.*` (`42501`).
    - `svc_api_login` can `SELECT` from `shared.*` and is denied `INSERT`/`UPDATE`/`DELETE` (`42501`).
    - Every table, sequence, and function in `shared` and `system` is owned by `app_schema_owner`.
    - Creating a dummy table in `shared` under `SET ROLE app_schema_owner` (simulating a subsequent migration) automatically grants `SELECT` to `app_api` and `SELECT, INSERT` to `app_worker` (and revokes `PUBLIC`), while a dummy table in `system` stays default-deny.
    - Only `app_worker` (not `app_api`, `app_relay`, or `PUBLIC`) can `EXECUTE` `system.ensure_monthly_partitions`.
  - Run `pytest tests/integration/test_member_login_grants.py` and verify any gap in `0001`–`0005` or `env.py` is caught (red → fix → green).
- **Implementation Notes (Green / Refactor):**
  - Drop temporary dummy tables in fixture teardown.
  - Keep any fix to `0001`–`0005` / `env.py` minimal and strictly faithful to `design.md` §8.
- **Definition of Done:**
  - [X] All assertions pass when connecting directly as member `LOGIN INHERIT` roles (zero `SET ROLE` in runtime connections).
  - [X] `ruff` clean.
  - [X] Committed as `test(db): verify member-login grants, ownership, and default privileges [T-011]`.

### `T-012`: PIT immutability, unique keys & lifecycle trigger tests

- **Status:** `[x]`
- **Links:** `REQ-010`, `REQ-012`, `AC-009`
- **Depends On:** `T-010`
- **Scope (Files / Components):**
  - `backend/tests/integration/test_pit_immutability_and_lifecycle.py`
- **Test-First Plan (Red):**
  - Write integration tests (using direct member `LOGIN INHERIT` roles) verifying `AC-009`:
    - Seed rows in **all 5 PIT tables** (`chain_snapshots`, `corporate_actions`, `corporate_events`, `dividends`, `risk_free_curves`).
    - `svc_worker_login` `UPDATE` and `DELETE` on **every** one of the 5 PIT tables raises `InsufficientPrivilege` (`42501`).
    - `svc_api_login` `INSERT`, `UPDATE`, and `DELETE` on **every** one of the 5 PIT tables raises `42501`.
    - Inserting a duplicate `(<natural_key>, known_at_ts_utc)` into **every** one of the 5 PIT tables raises `UniqueViolation` (`23505`).
    - `svc_worker_login` updating `status`, `effective_end_date`, and strictly increasing `known_at_ts_utc` on `shared.underlyings` succeeds and appends a row to `shared.underlyings_lifecycle_history`.
    - Same for `status`, `is_standard`, and strictly increasing `known_at_ts_utc` on `shared.option_contracts` → `shared.option_contracts_lifecycle_history`.
    - Updating immutable identity/terms columns (`ticker`, `market_code`, `strike`, `expiry_date`) raises `42501`.
    - Omitting/nulling or supplying non-increasing (`<= OLD`) `known_at_ts_utc` raises `23514` (or `23502`).
    - `svc_worker_login` and `svc_api_login` attempting direct `INSERT`, `UPDATE`, or `DELETE` on `shared.underlyings_lifecycle_history` or `shared.option_contracts_lifecycle_history` raises `42501`.
  - Run `pytest tests/integration/test_pit_immutability_and_lifecycle.py` and verify red → green.
- **Implementation Notes (Green / Refactor):**
  - Parameterize over all 5 PIT tables with `pytest.mark.parametrize` so none is skipped.
- **Definition of Done:**
  - [X] All parametrized negative and positive checks pass against PostgreSQL 16.
  - [X] `ruff` clean.
  - [X] Committed as `test(db): verify PIT append-only grants and lifecycle history triggers [T-012]`.

### `T-013`: Async SQLAlchemy engine, UoW & `PostgresMarketDataRepository` (`DISTINCT ON`)

- **Status:** `[x]`
- **Links:** `REQ-010`, `REQ-011`, `AC-008`
- **Depends On:** `T-004`, `T-010`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/persistence/engine.py` (async SQLAlchemy 2.x + `asyncpg` engine & `async_sessionmaker` factory)
  - `backend/src/options_copilot/adapters/persistence/uow.py` (`AsyncSqlAlchemyUnitOfWork`)
  - `backend/src/options_copilot/adapters/persistence/tables.py` (SQLAlchemy Core `Table` metadata for `shared.*` and `system.*`, optional helper if kept clean)
  - `backend/src/options_copilot/adapters/persistence/market_data_repo.py` (`PostgresMarketDataRepository`)
  - `backend/tests/integration/test_chain_snapshots_pit.py`
  - `backend/tests/integration/test_corporate_events_and_dividends_pit.py`
- **Test-First Plan (Red):**
  - Write `test_chain_snapshots_pit.py` (`AC-008`): insert rev1 (`2025-01-15T21:00Z`, `close=5.00`) and rev2 (`2025-01-16T12:00Z`, `close=5.10`) for `(O_AAPL, 2025-01-15)` (ensuring `2025_01` partition exists); assert `cutoff=2025-01-15T22:00Z` returns only rev1, `cutoff=2025-01-16T15:00Z` returns only rev2, and `cutoff=2025-01-15T20:00Z` returns empty. Also verify `ping()`.
  - Write `test_corporate_events_and_dividends_pit.py` (`AC-008` / `design.md` §13): seed earnings event with `fiscal_period='2026Q1'` whose `event_date` moves across revisions (before and after `cutoff`) plus a `cancelled` revision; seed `dividends` with `declaration_id` whose `ex_date` shifts and status changes to `cancelled`; assert `get_corporate_events_as_of` and `get_dividends_as_of` return only the latest revision `known_at_ts_utc <= cutoff` per drift-free key.
  - Run both test files and verify red.
- **Implementation Notes (Green / Refactor):**
  - Follow `design.md` §5.1 exact `SELECT DISTINCT ON (...) ... ORDER BY ..., known_at_ts_utc DESC` pattern.
  - Perform inserts with `svc_worker_login` and reads with `svc_api_login` to validate least-privilege compatibility.
  - Return immutable canonical dataclasses from `core/canonical/models.py`.
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] Both integration test files pass against PostgreSQL 16.
  - [X] `ruff` and `lint-imports` pass.
  - [X] Committed as `feat(persistence): add async UoW and PIT MarketDataRepository [T-013]`.

### `T-014`: `PostgresAuditLogRepository` & `PostgresOutboxRepository.add` (no `RETURNING`)

- **Status:** `[x]`
- **Links:** `REQ-013`, `REQ-015`, `REQ-018`, `AC-010`, `AC-012`
- **Depends On:** `T-013`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/persistence/audit_repo.py` (`PostgresAuditLogRepository`)
  - `backend/src/options_copilot/adapters/persistence/outbox_repo.py` (`PostgresOutboxRepository.add`)
  - `backend/tests/integration/test_outbox_atomicity.py`
  - `backend/tests/integration/test_insert_only_grants.py`
- **Test-First Plan (Red):**
  - Write `test_outbox_atomicity.py` (`AC-010`): inside `AsyncSqlAlchemyUnitOfWork`, insert a `shared.underlyings` row and call `outbox_repo.add(event)`; assert both exist after `commit()`; in a second test, raise an exception before commit and assert **neither** row exists (verified via `app_migrator`).
  - Write `test_insert_only_grants.py` (`AC-012`): connecting directly as `svc_api_login` and `svc_worker_login`, invoke `audit_repo.append(entry)` and `outbox_repo.add(event)` (and `audit_repo.append` as `svc_relay_login`); assert both succeed **without `RETURNING`** and return the exact client-generated UUID (verified stored via `app_migrator`); assert `SELECT`/`UPDATE`/`DELETE` on `system.audit_log` by all 3 roles and on `system.outbox_events` by `svc_api_login`/`svc_worker_login` raise `42501`.
  - Run both test files and verify red.
- **Implementation Notes (Green / Refactor):**
  - Use `sqlalchemy.insert(table).values(...)` with **no `.returning()`** per `design.md` §10.
  - Ensure `outbox_repo.add` defaults `status='PENDING'`, `attempts=0`, `next_attempt_at_utc=event.occurred_at_utc` (or `event.next_attempt_at_utc`).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] Both integration test files pass against PostgreSQL 16.
  - [X] `ruff` and `lint-imports` pass.
  - [X] Committed as `feat(persistence): add INSERT-only audit and outbox repositories without RETURNING [T-014]`.

### `T-015`: Outbox relay claim/mark (`SKIP LOCKED`, `SET LOCAL`) & `DedupeRepository`

- **Status:** `[x]`
- **Links:** `REQ-014`, `AC-011` (persistence & concurrency)
- **Depends On:** `T-014`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/persistence/outbox_repo.py` (`claim_pending`, `mark_published`, `mark_retry`, `mark_dead_letter`, `PostgresDedupeRepository`)
  - `backend/src/options_copilot/adapters/messaging/noop_publisher.py` (`NoopEventPublisher`)
  - `backend/tests/integration/test_outbox_relay.py` (persistence, `SKIP LOCKED`, `SET LOCAL`, dedupe cases)
- **Test-First Plan (Red):**
  - Write integration tests (as `svc_relay_login` member login) verifying:
    - Inside `claim_pending` transaction, `SHOW lock_timeout == '10s'`, `SHOW statement_timeout == '10s'`, and `SHOW idle_in_transaction_session_timeout == '15s'` (`design.md` §10 & §13).
    - Two concurrent `svc_relay_login` transactions polling 4 `PENDING` rows with `batch_size=2` claim disjoint sets (zero double-claim via `FOR UPDATE SKIP LOCKED`).
    - Rows with `next_attempt_at_utc > now_utc` are not claimed.
    - `mark_published`, `mark_retry`, and `mark_dead_letter` update status/fields accurately.
    - `PostgresDedupeRepository.try_record_processed` returns `True` on first call and `False` on duplicate `(event_id, consumer_name)`.
  - Run `pytest tests/integration/test_outbox_relay.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Execute `SET LOCAL lock_timeout = '10s'`, `SET LOCAL statement_timeout = '10s'`, `SET LOCAL idle_in_transaction_session_timeout = '15s'` at the start of every `claim_pending` call (using configurable values matching `settings.py`).
  - Use `INSERT INTO system.processed_events ... ON CONFLICT DO NOTHING` and check `result.rowcount == 1`.
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] All relay persistence & concurrency tests pass against PostgreSQL 16 (zero `time.sleep`).
  - [X] `ruff` and `lint-imports` pass.
  - [X] Committed as `feat(persistence): add SKIP LOCKED outbox claim, SET LOCAL timeouts, and dedupe repo [T-015]`.

### `T-016`: `OutboxRelayService` (backoff, timeout, DLQ + audit, crash recovery)

- **Status:** `[x]`
- **Links:** `REQ-014`, `AC-011`
- **Depends On:** `T-015`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/application/outbox_relay.py` (`OutboxRelayService`, backoff helper, error sanitizer)
  - `backend/tests/unit/test_outbox_relay_backoff.py`
  - `backend/tests/integration/test_outbox_relay.py` (end-to-end relay loop cases)
- **Test-First Plan (Red):**
  - Write unit tests in `test_outbox_relay_backoff.py` verifying:
    - Backoff sequence `2s, 4s, 8s, 16s, ...` capped at `300s` with injected deterministic `jitter_fn` (`0.0` and upper bound `min(1.0, raw_delay * 0.1)`).
    - `last_error` truncated to `2,000` chars with secret patterns redacted.
    - `publish_timeout_seconds` enforced via `asyncio.wait_for`.
  - Extend `test_outbox_relay.py` (`AC-011`) verifying:
    - Publisher failure on attempts `1..max_attempts - 1` keeps `status='PENDING'`, increments `attempts`, and advances `next_attempt_at_utc`.
    - Publisher timeout (`asyncio.TimeoutError`) is treated as a retryable failure.
    - Publisher failure on attempt `max_attempts` sets `status='DEAD_LETTER'`, stores `last_error`, and inserts an `OUTBOX_DEAD_LETTER` row into `system.audit_log` in the same transaction (verified via `app_migrator`).
    - Crash simulation (exception/rollback immediately **after** `publisher.publish(event)` succeeds and **before** `mark_published`): next poll redelivers the same `event_id`, idempotent consumer using `DedupeRepository` applies side effect **exactly once**, and row transitions to `PUBLISHED` with `published_at_utc`.
  - Run unit and integration tests and verify red.
- **Implementation Notes (Green / Refactor):**
  - `application/outbox_relay.py` depends **only** on `core/` ports/models (never `adapters/`).
  - For crash-between-publish-and-mark test, inject a fake `EventPublisher` backed by `PostgresDedupeRepository` + a counter, and wrap `mark_published` (or UoW commit) to raise once.
  - Keep `run_once()` / `poll_once()` synchronous-step friendly for tests (no `time.sleep` or infinite loops in unit/integration tests).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] Both `test_outbox_relay_backoff.py` and `test_outbox_relay.py` pass (zero `time.sleep`).
  - [X] `ruff` and `lint-imports` pass.
  - [X] Committed as `feat(application): implement OutboxRelayService with backoff, DLQ, and dedupe [T-016]`.

### `T-017`: `PostgresPartitionMaintainer` & `PartitionMaintenanceUseCase`

- **Status:** `[x]`
- **Links:** `REQ-019`, `AC-015`
- **Depends On:** `T-013`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/persistence/partition_repo.py` (`PostgresPartitionMaintainer`)
  - `backend/src/options_copilot/application/partitions.py` (`PartitionMaintenanceUseCase`)
  - `backend/tests/integration/test_partition_maintenance.py`
- **Test-First Plan (Red):**
  - Write `test_partition_maintenance.py` (`AC-015`) running as `svc_worker_login` with injected `Clock` at `2026-01-15T12:00:00Z`:
    - `ensure_future_partitions` creates `2026_01`, `2026_02`, `2026_03`, `2026_04` for both `shared.chain_snapshots` and `system.audit_log`.
    - Running a second time returns `[]` (idempotent no-op).
    - Inserting rows at `2026-01-31T23:59:59Z` and `2026-02-01T00:00:00Z` into `system.audit_log` (and `as_of_date = 2026-01-31` and `2026-02-01` into `shared.chain_snapshots`) succeeds and lands in the exact `2026_01` and `2026_02` child partitions (verified via `tableoid::regclass` as `app_migrator`).
    - `count_future_partitions('shared', 'chain_snapshots', date(2026, 1, 15))` returns `3` (strictly greater than `2026-01`), and `svc_api_login` can execute it too (for readiness).
  - Run `pytest tests/integration/test_partition_maintenance.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Use the exact `pg_inherits` / `pg_class` / `pg_namespace` SQL from `design.md` §9 for `count_future_partitions`.
  - Verify `svc_api_login` can query `pg_inherits` / `pg_class` / `to_regclass('system.audit_log')` without needing `SELECT` on `system.audit_log` rows (it already has `USAGE` on `system` and `pg_catalog` is readable).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] `pytest tests/integration/test_partition_maintenance.py` passes against PostgreSQL 16.
  - [X] `ruff` and `lint-imports` pass.
  - [X] Committed as `feat(persistence): add partition maintainer and maintenance use case [T-017]`.

### `T-018`: `RedisCache` & `RedisRateLimiter` (`PTTL` + injected `Clock`)

- **Status:** `[x]`
- **Links:** `REQ-016`, `AC-013`
- **Depends On:** `T-004`, `T-008`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/cache/redis_adapter.py` (`RedisCache`, `RedisRateLimiter`)
  - `backend/tests/unit/test_rate_limiter_clock.py`
  - `backend/tests/integration/test_redis_cache.py`
- **Test-First Plan (Red):**
  - Write `test_rate_limiter_clock.py` (`AC-013`): using a fake/injected `Clock` and in-memory Redis stub (or fake backend), assert `allow(key, limit=2, window_seconds=60)` returns `True, True, False` in window 1, then advancing `Clock` by `60s` resets the window and returns `True` — **zero `time.sleep`**.
  - Write `test_redis_cache.py` (`AC-013`): against real `testcontainers` Redis, assert `set(key, b"val", ttl_seconds=30)` makes `get(key) == b"val"`, raw Redis `PTTL(key)` is strictly in `(0, 30_000]` ms, `delete(key)` removes it, `ping()` returns `True`, and `RedisRateLimiter.allow(key, limit=2, window_seconds=60)` returns `True, True, False` (plus optional key-prefix/tenant scoping isolation).
  - Run both test files and verify red.
- **Implementation Notes (Green / Refactor):**
  - Use `redis.asyncio` and an atomic Redis operation (e.g., fixed-window key bucketed by `int(clock.now_utc().timestamp()) // window_seconds` with a Lua script for atomic `INCR` + `EXPIRE` on first hit) so window expiry is strictly deterministic via the injected `Clock`.
  - Support optional `key_prefix` for tenant/namespace scoping.
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] Both unit and integration tests pass with **zero `time.sleep`**.
  - [X] `ruff` and `lint-imports` pass.
  - [X] Committed as `feat(cache): add RedisCache and atomic RedisRateLimiter adapters [T-018]`.

### `T-019`: OpenTelemetry setup & structured JSON logging with redaction

- **Status:** `[x]`
- **Links:** `REQ-017`, `AC-014` (observability)
- **Depends On:** `T-001`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/observability/otel.py` (`configure_observability`, `redact_sensitive_fields`, metric instrument helpers)
  - `backend/tests/unit/test_observability.py`
- **Test-First Plan (Red):**
  - Write unit tests verifying:
    - `configure_observability` works in test mode (using `InMemorySpanExporter`, no network OTLP calls) and attaches `service.name`, `service.version`, `deployment.environment` resource attributes.
    - `structlog` outputs JSON containing `trace_id`, `span_id`, `correlation_id`, `service`, `env`.
    - `redact_sensitive_fields` strips/replaces `authorization`, `password`, `api_key`, `token`, and `secret` keys (case-insensitive) including nested dicts.
  - Run `pytest tests/unit/test_observability.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Follow `design.md` §12 (`TracerProvider`, `MeterProvider`, `FastAPIInstrumentor`, `SQLAlchemyInstrumentor`, `RedisInstrumentor`, key metrics).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] `pytest tests/unit/test_observability.py`, `ruff`, and `lint-imports` pass.
  - [X] Committed as `feat(observability): add OpenTelemetry setup and redacted JSON logging [T-019]`.

### `T-020`: OpenAPI v1 contract (`contracts/openapi-v1.yaml`) & API Pydantic DTOs

- **Status:** `[x]`
- **Links:** `REQ-017`, `AC-014` (contract)
- **Depends On:** `T-001`
- **Scope (Files / Components):**
  - `contracts/openapi-v1.yaml` (verbatim OpenAPI 3.1.0 contract from `design.md` §7)
  - `backend/src/options_copilot/api/schemas.py` (`HealthStatus`, `ReadinessChecks`, `ReadinessStatus`, `MarketsResponse`, `MarketSummary`, `ErrorResponse`)
  - `backend/tests/unit/test_api_schemas.py`
- **Test-First Plan (Red):**
  - Write unit tests verifying:
    - `contracts/openapi-v1.yaml` parses as valid OpenAPI 3.1.0 YAML with paths `/health/live`, `/health/ready`, `/api/v1/markets`, `/api/v1/markets/{code}`.
    - All Pydantic DTOs enforce `extra="forbid"` (`additionalProperties: false`) and match required fields/enums in `design.md` §7.
  - Run `pytest tests/unit/test_api_schemas.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Use `model_config = ConfigDict(extra="forbid", frozen=True)` on all DTOs.
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] `pytest tests/unit/test_api_schemas.py`, `ruff`, and `lint-imports` pass.
  - [X] Committed as `feat(contracts): add OpenAPI v1 contract and Pydantic API schemas [T-020]`.

### `T-021`: `ListMarketsUseCase`, `GetMarketUseCase` & `ReadinessCheckUseCase`

- **Status:** `[x]`
- **Links:** `REQ-006`, `REQ-017`, `REQ-019`, `AC-006`, `AC-014`
- **Depends On:** `T-004`, `T-006`, `T-017`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/application/markets.py` (`ListMarketsUseCase`, `GetMarketUseCase`)
  - `backend/src/options_copilot/application/health.py` (`ReadinessCheckUseCase`, `ReadinessResult`)
  - `backend/tests/unit/test_markets_and_health_use_cases.py`
- **Test-First Plan (Red):**
  - Write unit tests verifying:
    - `ListMarketsUseCase` and `GetMarketUseCase` delegate to `MarketGate` (returns visible profiles in `dev`/`prod`, raises `MarketUnavailableError` for hidden/unknown).
    - `ReadinessCheckUseCase` returns `ready=True` when all 5 checks pass (`database`, `redis`, `market_profiles`, `partitions`, `live_markets`).
    - Returns `ready=False` individually when: (1) `db.ping()` is `False` or raises, (2) `redis.ping()` is `False` or raises, (3) market profiles unloaded, (4) `chain_snapshots` future partitions `< 2`, (5) `audit_log` future partitions `< 2`, (6) `APP_ENV == "prod"` and `len(live_markets) == 0`.
    - Returns `ready=True` when `APP_ENV == "dev"` and `len(live_markets) == 0` (if other 4 checks pass).
  - Run `pytest tests/unit/test_markets_and_health_use_cases.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Catch dependency ping exceptions inside `ReadinessCheckUseCase` and map to `False` (never leak stack traces or connection strings).
  - Depend strictly on `core/` ports/models (no `adapters/`).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] `pytest tests/unit/test_markets_and_health_use_cases.py`, `ruff`, and `lint-imports` pass.
  - [X] Committed as `feat(application): add markets and readiness check use cases [T-021]`.

### `T-022`: FastAPI routers (`routes_health`, `routes_markets`) & `dependencies.py`

- **Status:** `[x]`
- **Links:** `REQ-006`, `REQ-017`, `AC-006`, `AC-014`
- **Depends On:** `T-020`, `T-021`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/api/dependencies.py` (`Depends` placeholders overridden/wired by `bootstrap/`)
  - `backend/src/options_copilot/api/routes_health.py` (`GET /health/live`, `GET /health/ready`)
  - `backend/src/options_copilot/api/routes_markets.py` (`GET /api/v1/markets`, `GET /api/v1/markets/{code}`)
  - `backend/tests/unit/test_api_routes.py`
- **Test-First Plan (Red):**
  - Write unit tests using a minimal FastAPI app + `httpx.AsyncClient(ASGITransport(...))` and `dependency_overrides` with fakes:
    - `GET /health/live` → `200` `{"status": "ok"}`.
    - `GET /health/ready` → `200` when ready, `503` when not ready (boolean checks only).
    - `GET /api/v1/markets` → `200` `{"markets": [...]}` (no `TODO-legal` or internal vendor notes leaked).
    - `GET /api/v1/markets/{code}` → `200` when visible; `404` with exact `{"code": "MARKET_NOT_FOUND", "message": "Market not found."}` when `MarketUnavailableError` is raised.
  - Run `pytest tests/unit/test_api_routes.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - Validate path parameter `code` against `^[a-z]{2,4}$` (or return `404` consistently if invalid — verify OpenAPI v1 compatibility).
  - Do **not** import `options_copilot.adapters` (contract #8).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] `pytest tests/unit/test_api_routes.py`, `ruff`, and `lint-imports` pass.
  - [X] Committed as `feat(api): add health and markets FastAPI routers [T-022]`.

### `T-023`: Bootstrap composition root (`settings`, `container`, entrypoints)

- **Status:** `[x]`
- **Links:** `REQ-004`, `REQ-005`, `REQ-014`, `REQ-017`, `REQ-019`, `AC-004`, `AC-005`, `AC-011` (timeout invariant)
- **Depends On:** `T-006`, `T-007`, `T-016`, `T-017`, `T-018`, `T-019`, `T-022`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/bootstrap/settings.py` (`Settings` via `pydantic-settings`; validates `publish_timeout_seconds < lock_timeout_seconds < idle_in_transaction_session_timeout_seconds` at startup)
  - `backend/src/options_copilot/bootstrap/container.py` (wires concrete adapters → ports → use cases; supports optional adapter overrides for synthetic market `xx` / tests)
  - `backend/src/options_copilot/bootstrap/api_app.py` (`create_app(settings=...)` FastAPI factory + lifespan loading market profiles & initializing OTel)
  - `backend/src/options_copilot/bootstrap/relay_main.py` (outbox relay entrypoint loop)
  - `backend/src/options_copilot/bootstrap/partition_job_main.py` (partition-maintenance CLI/job entrypoint)
  - `backend/tests/unit/test_settings_validation.py`
- **Test-First Plan (Red):**
  - Write unit tests verifying:
    - Default timeout settings satisfy `publish_timeout < lock_timeout < idle_in_transaction_session_timeout` (`5.0 < 10.0 < 15.0`).
    - Violating `publish_timeout >= lock_timeout` or `lock_timeout >= idle_in_transaction_session_timeout` raises `ValidationError` at startup.
    - Starting `create_app` with an invalid markets directory aborts startup with `MarketProfileValidationError` (`AC-005`).
    - Zero hardcoded secrets or default DB passwords in `settings.py` (`CR-SEC-002`).
  - Run `pytest tests/unit/test_settings_validation.py` and verify red.
- **Implementation Notes (Green / Refactor):**
  - `bootstrap/` is the **only** package importing `options_copilot.adapters` (contract #8).
  - Add `correlation_id` middleware in `api_app.py` (reading/generating `X-Correlation-Id` and binding to `structlog` contextvars).
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] `pytest tests/unit/test_settings_validation.py`, `ruff`, and `lint-imports` pass.
  - [X] Committed as `feat(bootstrap): add composition root, settings validation, and entrypoints [T-023]`.

### `T-024`: Integration & contract tests: markets API, health API & OpenAPI v1

- **Status:** `[x]`
- **Links:** `REQ-006`, `REQ-017`, `REQ-019`, `AC-006`, `AC-014`
- **Depends On:** `T-023`
- **Scope (Files / Components):**
  - `backend/tests/integration/test_markets_api.py`
  - `backend/tests/integration/test_health_api.py`
  - `backend/tests/contract/test_openapi_v1.py`
- **Test-First Plan (Red):**
  - Write `test_markets_api.py` (`AC-006`):
    - In `APP_ENV=dev`: `GET /api/v1/markets` returns `us` and omits `ca`/`in`; `GET /api/v1/markets/ca` and `GET /api/v1/markets/zz` return **byte-identical `404`** status and JSON body.
    - In `APP_ENV=prod`: `GET /api/v1/markets` returns `{"markets": []}`; `GET /api/v1/markets/us`, `/ca`, and `/zz` return **byte-identical `404`** status and JSON body.
  - Write `test_health_api.py` (`AC-014`):
    - Healthy Postgres + Redis + loaded profiles + `>= 2` future partitions (`APP_ENV=dev`): `/health/live` → `200`, `/health/ready` → `200`.
    - Each failure mode returns `/health/ready` → `503` while `/health/live` stays `200`: DB unreachable, Redis unreachable, `< 2` future partitions (drop future partitions temporarily or inject `Clock` shifted forward), `APP_ENV=prod` with 0 live markets.
  - Write `test_openapi_v1.py` (`AC-014`):
    - Load `contracts/openapi-v1.yaml` and validate live FastAPI responses for `/health/live`, `/health/ready`, `/api/v1/markets`, `/api/v1/markets/us`, and `/api/v1/markets/zz` (`404`) against the OpenAPI v1 schema (using `schemathesis` / `jsonschema`).
  - Run all three test files and verify red → green.
- **Implementation Notes (Green / Refactor):**
  - Connect the API test container using `svc_api_login` (direct member `LOGIN INHERIT` role) to verify readiness works under real least-privilege API grants.
- **Definition of Done:**
  - [X] All integration and contract tests pass against real PostgreSQL 16 + Redis (zero `time.sleep`).
  - [X] `ruff` clean.
  - [X] Committed as `test(api): add markets, health, and OpenAPI v1 contract tests [T-024]`.

### `T-025`: Full synthetic market `xx` fitness test (contract #10) & quality gate

- **Status:** `[x]`
- **Links:** `REQ-002`, `REQ-003`, `AC-003`
- **Depends On:** `T-007b`, `T-023`, `T-024`
- **Scope (Files / Components):**
  - `backend/tests/architecture/test_synthetic_market_xx.py` (extends `T-007b`)
  - `backend/tests/architecture/fixtures/xx.yaml` (or generated inside `tmp_path` from schema-valid fixture)
- **Test-First Plan (Red):**
  - Extend `test_synthetic_market_xx.py` (`AC-003` / contract #10, building on `T-007b`):
    - Register the valid `xx.yaml` (`market_code: xx`, `enabled: true`, `go_live: false`) and in-memory `MarketDataAdapter` stub strictly via `bootstrap/container.py`.
    - Assert `xx` is loaded, exposed by the container's `MarketProfileRegistry` and `MarketGate` (in `dev`), and `get_latest_chain` / `get_history` return canonical `ChainSnapshot` instances with zero edits to `core/`, `engines/`, `compliance/`, `ai/`, `application/`, or `api/`.
  - Run `pytest tests/architecture/test_synthetic_market_xx.py` and verify red → green.
- **Implementation Notes (Green / Refactor):**
  - Run the complete `M00a` quality gate as final verification before `/spec-verify`:
    - `uv --directory backend run lint-imports`
    - `uv --directory backend run ruff check` and `ruff format --check`
    - `uv --directory backend run mypy --strict src/options_copilot/core`
    - `uv --directory backend run pytest --cov=options_copilot --cov-branch` (verify line `>= 80%`, branch `>= 70%`, `core/` `>= 90%`)
    - Assert zero occurrences of `time.sleep` in `backend/tests/`
    - `.\agentkit\core\scripts\validate.ps1` and `python .\agentkit\project\scripts\validate_markets.py`
- **Definition of Done:**
  - [X] Synthetic market `xx` fitness test passes with zero core/app/api edits.
  - [X] All 10 boundary contracts, `ruff`, `mypy --strict`, coverage targets, no-`time.sleep` check, `validate.ps1`, and `validate_markets.py` pass.
  - [X] Committed as `test(architecture): add synthetic market xx fitness test (contract 10) [T-025]`.

### `T-026`: M00a-R — Millisecond timeouts, `market_code` `^[a-z]{2,4}$` & OpenAPI `422` DTO

- **Status:** `[x]`
- **Links:** `REQ-006`, `REQ-007`, `AC-006`, `AC-011`, `AC-014` (`B-01`, `B-04`, `V-02`)
- **Depends On:** `T-025`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/persistence/outbox_repo.py` (accept/emit millisecond-precision `SET LOCAL` timeouts via `lock_timeout_ms`, `statement_timeout_ms`, `idle_in_transaction_session_timeout_ms`, preserving backwards-compatible defaults)
  - `backend/src/options_copilot/bootstrap/settings.py` & `container.py` (validate effective integer milliseconds: `0 < publish_ms < lock_ms < idle_ms` and `0 < statement_ms < idle_ms`; pass ms without truncation)
  - `backend/src/options_copilot/core/canonical/models.py` (`_MARKET_CODE_RE = re.compile(r"^[a-z]{2,4}$")`)
  - `backend/src/options_copilot/api/routes_markets.py` (return safe `ErrorResponse(code="INVALID_MARKET_CODE", message="Invalid market code.")` with HTTP `422` on malformed `code`, preserving byte-identical `404` for valid unknown/disabled/non-live codes)
  - `backend/tests/unit/test_settings_validation.py`, `test_canonical_models.py`, `test_api_schemas.py`, `test_api_routes.py`, `backend/tests/integration/test_outbox_relay.py`, `backend/tests/contract/test_openapi_v1.py`
- **Test-First Plan (Red):**
  - Add boundary tests for `publish=5.0, lock=5.5, idle=6.0` (passes; PostgreSQL `SHOW lock_timeout == '5500ms'`, `SHOW statement_timeout`, and `SHOW idle_in_transaction_session_timeout` verified), invalid `statement_timeout >= idle`, non-finite values, and sub-millisecond fractional rejection (e.g. `5.0001s` raises `ValidationError` — deterministic `Decimal(str(v)) * 1000` conversion, zero float rounding).
  - Add canonical model tests accepting `us`, `abc`, `abcd` and rejecting `a`, `abcde`, `US`.
  - Add API & OpenAPI contract tests verifying malformed `code` returns HTTP `422` with `ErrorResponse` matching `contracts/openapi-v1.yaml`, while `ca`/`us`/`zz` retain byte-identical `404`.
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] All unit, integration (PostgreSQL 16), contract, `ruff`, `mypy --strict`, and `lint-imports` checks pass.
  - [X] Committed as `fix(core,persistence,api): use ms timeouts, align market_code regex and 422 DTO [T-026]`.

### `T-027`: M00a-R — OTel runtime wiring, `sync_engine`, metrics hooks & readiness/cleanup

- **Status:** `[x]`
- **Links:** `REQ-017`, `AC-014` (`V-01`, `B-02`, `B-03`, `OP-01`)
- **Depends On:** `T-026`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/observability/otel.py` (instrument `AsyncEngine.sync_engine` when `sqlalchemy_engine` is passed; guard once-per-process global provider registration; prevent duplicate instrumentation via per-engine/ref-counted tracking; uninstrument owned registrations and shut down providers on shutdown)
  - `backend/src/options_copilot/application/health.py` (optional `on_check_error: Callable[[str, Exception], None] | None = None`)
  - `backend/src/options_copilot/application/outbox_relay.py` & `partitions.py` (optional lightweight metric recording callbacks/hooks — zero `adapters/` imports)
  - `backend/src/options_copilot/bootstrap/{container.py,api_app.py,relay_main.py,partition_job_main.py}` (distinct default `service_name` per runtime entrypoint; enable instrumentation in runtime entrypoints without OTLP network export unless `OTLP_ENDPOINT` is set; wire `http.server.duration`, `outbox.*`, and `partitions.future_months` hooks; wire sanitized `on_check_error` logging; best-effort `Container.shutdown()` and partial-build cleanup)
  - `backend/tests/unit/test_observability.py`, `test_markets_and_health_use_cases.py`, `test_settings_validation.py`, `backend/tests/integration/test_outbox_relay.py` (or dedicated `test_telemetry_wiring.py`)
- **Test-First Plan (Red):**
  - Verify in-memory span exporter & metric reader capture spans and metric measurements for representative HTTP, DB (`AsyncEngine`), Redis, relay, and partition operations with zero OTLP network calls and no duplicate instrumentation across repeated builds/shutdowns.
  - Verify `ReadinessCheckUseCase` `on_check_error` receives DB/Redis/partition exceptions, bootstrap logs sanitized `dependency` + `error_type` + redacted message, and HTTP `503` remains booleans-only.
  - Verify fault-injected `Container.shutdown()` still closes remaining resources after one cleanup failure.
- **Definition of Done:**
  - [X] Failing tests written first and verified red.
  - [X] All unit, integration, `ruff`, `mypy --strict`, and `lint-imports` (10/10 kept) checks pass.
  - [X] Committed as `fix(bootstrap,observability): wire OTel runtime telemetry, readiness hook, and safe shutdown [T-027]`.

### `T-028`: M00a-R — Full regression, `verification-report.md` & `INDEX.md` sync

- **Status:** `[x]`
- **Links:** `AC-001`–`AC-016` (`D-01`, `D-02`)
- **Depends On:** `T-027`
- **Scope (Files / Components):**
  - `agentkit/project/specifications/M00a-platform-core/verification-report.md` (`status: In Review`)
  - `agentkit/project/specifications/M00a-platform-core/INDEX.md` (sync versions, statuses, commits, deferred items)
- **Definition of Done:**
  - [X] Full clean `pytest --cov=options_copilot --cov-branch` passes (line `>= 80%`, branch `>= 70%`, `core/` `>= 90%`).
  - [X] `ruff check`, `ruff format --check`, `lint-imports`, `mypy --strict src/options_copilot/core`, `validate_markets.py`, and `validate.ps1` pass.
  - [X] `verification-report.md` written with `status: In Review` and deferred items recorded with owner/milestone.
  - [X] Committed as `docs(M00a): add verification report and sync spec index [T-028]`.

### `T-029`: M00a-R2 — Outbox reliability (`F1`, `F2`, `F8`, `F10`)

- **Status:** `[x]`
- **Links:** `AC-017`, `AC-018`, `AC-024`, `AC-026` (`F1`, `F2`, `F8`, `F10`)
- **Depends On:** `T-028`
- **Scope (Files / Components):**
  - `backend/migrations/versions/0006_r2_integrity_and_hardening.py` (additive migration covering all `M00a-R2` DDL per `design.md` §10.3; `0001`–`0005` untouched)
  - `backend/src/options_copilot/core/canonical/enums.py` (`OutboxStatus.PROCESSING`), `core/ports/persistence.py` (lease-fenced `OutboxRepository` signatures)
  - `backend/src/options_copilot/adapters/persistence/{tables.py,outbox_repo.py}` (lease-based claim committing before publish, `ORDER BY occurred_at_utc ASC, event_id ASC`, conditional `lease_token` finalize updates returning `bool`, constructor `lock_ms < idle_ms` / `statement_ms < idle_ms` validation)
  - `backend/src/options_copilot/application/outbox_relay.py` (two-phase lease claim in bounded sequential sub-batches `max_claim_size = max(1, (lease_ms // publish_ms) - 1)` so queued events cannot starve leases → publish outside tx → per-event fenced finalize UoW; per-event `clock.now_utc()`; `publish_timeout_ms < lease_duration_ms` validation; emit `dead_letter_audit_failure` metric/callback on audit insert rollback)
  - `backend/src/options_copilot/bootstrap/{settings.py,container.py}` (`lease_duration_seconds=30.0`, fail-closed `ConfigurationError` for `NoopEventPublisher` in `APP_ENV=prod`)
  - `backend/tests/integration/test_outbox_relay.py`, `tests/unit/test_outbox_relay_backoff.py`, `tests/unit/test_settings_validation.py`, `tests/integration/test_markets_api.py`, `tests/integration/test_health_api.py`, `tests/integration/test_migrations.py` (0006 upgrade backfill, downgrade active-lease abort, and downgrade corporate-action history-loss abort)
- **Definition of Done:**
  - [X] Failing tests written first covering `AC-017`, `AC-018`, `AC-024`, `AC-026` (per-event isolation, no lock held during publish, expired lease reclaim, stale worker fencing, equal-timestamp tie-breaker, repo timeout validation, fail-closed `prod` publisher).
  - [X] Unit, PostgreSQL 16 integration, `ruff`, `mypy --strict`, and `lint-imports` pass (zero `time.sleep`).
  - [X] Committed as `fix(outbox): implement lease-based relay, fail-closed prod publisher, and ordering [T-029]`.

### `T-030`: M00a-R2 — Historical partitions (`F3`)

- **Status:** `[x]`
- **Links:** `AC-019` (`F3`)
- **Depends On:** `T-029`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/core/ports/persistence.py` (`PartitionMaintainer.ensure_partition_range`)
  - `backend/src/options_copilot/adapters/persistence/partition_repo.py` (`PostgresPartitionMaintainer.ensure_partition_range`)
  - `backend/tests/integration/test_partition_maintenance.py` (historical range backfill, idempotency, row routing, `svc_api_login` denied)
- **Definition of Done:**
  - [X] Failing tests written first covering `AC-019`.
  - [X] PostgreSQL 16 integration tests, `ruff`, `mypy --strict`, and `lint-imports` pass.
  - [X] Committed as `feat(persistence): add bounded historical partition range helper [T-030]`.

### `T-031`: M00a-R2 — Lifecycle PIT reconstruction (`F4`)

- **Status:** `[x]`
- **Links:** `AC-020` (`F4`)
- **Depends On:** `T-029`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/core/ports/persistence.py` (`get_underlying_as_of`, `get_contract_as_of`)
  - `backend/src/options_copilot/adapters/persistence/market_data_repo.py` (history-based `as_of` reconstruction, naive `cutoff` and `start_date > end_date` validation, `.astimezone(UTC)` on all read `TIMESTAMPTZ` columns)
  - `backend/tests/integration/test_pit_immutability_and_lifecycle.py` (all 5 reconstruction cases: before initial `known_at`, before first update, between updates, after latest update, multiple revisions; `predecessor_id` & `is_standard`; non-UTC session timezone; naive `cutoff`; `effective_end_date < effective_start_date` `23514`)
- **Definition of Done:**
  - [X] Failing tests written first covering `AC-020`.
  - [X] PostgreSQL 16 integration tests, `ruff`, `mypy --strict`, and `lint-imports` pass.
  - [X] Committed as `feat(persistence): add lifecycle PIT reconstruction and UTC/cutoff guards [T-031]`.

### `T-032`: M00a-R2 — Corporate action revisions (`F5`)

- **Status:** `[x]`
- **Links:** `AC-021` (`F5`)
- **Depends On:** `T-031`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/core/canonical/{enums.py,models.py}` (`CorporateActionStatus` enum; `corporate_action_key` and `status` on `CorporateAction`)
  - `backend/src/options_copilot/adapters/persistence/{tables.py,market_data_repo.py}` (persist & `DISTINCT ON (underlying_id, corporate_action_key)` before `effective_date` window filter)
  - `backend/src/options_copilot/adapters/markets/us/fixtures.py` & affected unit/integration tests (`test_canonical_models.py`, `test_chain_snapshots_pit.py`, `test_pit_immutability_and_lifecycle.py`)
- **Definition of Done:**
  - [X] Failing tests written first covering `AC-021` (moved `effective_date`, cancellation, invalid `action_type`/`status`/ratio `23514`).
  - [X] Unit, PostgreSQL 16 integration, `ruff`, `mypy --strict`, and `lint-imports` pass.
  - [X] Committed as `feat(core,persistence): add drift-free corporate_action_key and status [T-032]`.

### `T-033`: M00a-R2 — Database security (`F6`, `F7`, `F9`)

- **Status:** `[x]`
- **Links:** `AC-022`, `AC-023`, `AC-025` (`F6`, `F7`, `F9`)
- **Depends On:** `T-029`
- **Scope (Files / Components):**
  - `backend/tests/integration/test_member_login_grants.py` (negative `svc_relay_login` `UPDATE` tests on `payload`/`headers`/etc. returning `42501`; `shared` default-privilege revoke test; `0006` upgrade/downgrade test)
  - `backend/tests/integration/test_partition_maintenance.py` (negative `SECURITY DEFINER` input validation tests returning `22023` for `NULL`, negative, `> 36`, `start > end`, out-of-range dates)
- **Definition of Done:**
  - [X] All negative privilege and `SECURITY DEFINER` boundary tests pass against PostgreSQL 16.
  - [X] `ruff` and `lint-imports` pass.
  - [X] Committed as `test(security): verify R2 column-level relay grants and SECURITY DEFINER bounds [T-033]`.

### `T-034`: M00a-R2 — Final verification

- **Status:** `[x]`
- **Links:** `AC-001`–`AC-026`
- **Depends On:** `T-030`, `T-032`, `T-033`
- **Scope (Files / Components):**
  - `agentkit/project/specifications/M00a-platform-core/verification-report.md` (`status: In Review`, updated with `AC-017`–`AC-026` and fresh post-R2 coverage)
  - `agentkit/project/specifications/M00a-platform-core/INDEX.md` (sync versions, commits, statuses)
- **Definition of Done:**
  - [X] Full clean `pytest --cov=options_copilot --cov-branch` passes (line `>= 80%`, branch `>= 70%`, `core/` `>= 90%`).
  - [X] `ruff`, `lint-imports`, `mypy --strict`, `validate_markets.py`, and `validate.ps1` pass.
  - [X] Committed as `docs(M00a): update verification report for M00a-R2 [T-034]`.

### `T-035`: `R2-REV` — Expired-lease fence, pre-publish lease margin & snapshot timestamp guard

- **Status:** `[x]`
- **Links:** `AC-027`, `AC-028` (`R2-REV-01`, `R2-REV-02`, `R2-REV-03`)
- **Depends On:** `T-034`
- **Scope (Files / Components):**
  - `backend/src/options_copilot/adapters/persistence/outbox_repo.py` (`clock_timestamp()` lease authority on reclaim/claim and `AND locked_until_utc > clock_timestamp()` in `mark_published`, `mark_retry`, `mark_dead_letter`)
  - `backend/src/options_copilot/application/outbox_relay.py` (`outbox_lease_safety_margin_seconds=2.0`; `lease_duration_seconds=30.0`; `publish_timeout_seconds=5.0`; injected monotonic elapsed-time source measures elapsed time since `claim_started_mono`, not wall-clock subtraction; require `remaining_budget_ms > publish_timeout_ms + safety_margin_ms`, skip warning + metric, never mark skipped event `PUBLISHED`)
  - `backend/src/options_copilot/bootstrap/{settings.py,container.py}` & `adapters/observability/otel.py` (`outbox_lease_safety_margin_seconds=2.0`, `outbox.publish.skipped_lease_budget` counter)
  - `backend/src/options_copilot/core/canonical/models.py` (`ChainSnapshot` `as_of_ts_utc <= known_at_ts_utc`) & `adapters/persistence/market_data_repo.py` (`as_of_ts_utc <= cutoff_utc AND known_at_ts_utc <= cutoff_utc`)
  - `backend/tests/unit/{test_outbox_relay_backoff.py,test_canonical_models.py,test_settings_validation.py}`, `backend/tests/integration/{test_outbox_relay.py,test_chain_snapshots_pit.py,test_member_login_grants.py}`
    - Deterministic unit coverage MUST use a fake injected monotonic source and fixed elapsed samples (including exact equality `remaining_budget_ms == publish_timeout_ms + safety_margin_ms`, which skips), with zero `time.sleep`; PostgreSQL authoritative expiry is covered with real PostgreSQL integration/clock assertions.
  - `agentkit/project/specifications/M00a-platform-core/{verification-report.md,INDEX.md}` (updated post-fix regression numbers, `status: In Review`)
- **Definition of Done:**
  - [x] Failing tests written first covering `AC-027` and `AC-028` (zero `time.sleep`).
  - [x] Full `pytest --cov=options_copilot --cov-branch` (357 passed; overall line `>= 80%`, branch `>= 70%`, `core/` line `>= 90%`, branch `>= 90%`), `ruff`, `ruff format --check`, `mypy --strict`, `lint-imports`, and `validate_markets.py` pass.
  - [x] Committed as `fix(outbox,core,persistence): resolve R2-REV-01..03 review findings [T-035]`.

---

## Coverage Check

### Requirements & Acceptance Criteria (`requirements.md` v0.2.1)

| Requirement | Acceptance Criteria    | Covered By Task(s)                                               |
| ----------- | ---------------------- | ---------------------------------------------------------------- |
| `REQ-001` | `AC-001`             | `T-001`, `T-007`                                             |
| `REQ-002` | `AC-001`, `AC-002` | `T-001`, `T-002`, `T-025`                                  |
| `REQ-003` | `AC-003`             | `T-007b`, `T-025`                                            |
| `REQ-004` | `AC-004`             | `T-005`, `T-023`                                             |
| `REQ-005` | `AC-004`, `AC-005` | `T-005`, `T-023`                                             |
| `REQ-006` | `AC-006`             | `T-006`, `T-021`, `T-022`, `T-024`                       |
| `REQ-007` | `AC-007`             | `T-003`                                                        |
| `REQ-008` | `AC-007`             | `T-004`, `T-006`                                             |
| `REQ-009` | `AC-007`             | `T-007`                                                        |
| `REQ-010` | `AC-008`, `AC-009` | `T-008`, `T-009`, `T-012`, `T-013`                       |
| `REQ-011` | `AC-008`             | `T-013`                                                        |
| `REQ-012` | `AC-009`             | `T-009`, `T-010`, `T-012`                                  |
| `REQ-013` | `AC-010`, `AC-012` | `T-009`, `T-014`                                             |
| `REQ-014` | `AC-011`             | `T-009`, `T-015`, `T-016`, `T-023`                       |
| `REQ-015` | `AC-012`             | `T-009`, `T-010`, `T-014`                                  |
| `REQ-016` | `AC-013`             | `T-018`                                                        |
| `REQ-017` | `AC-014`             | `T-019`, `T-020`, `T-021`, `T-022`, `T-023`, `T-024` |
| `REQ-018` | `AC-012`             | `T-008`, `T-010`, `T-011`, `T-014`                       |
| `REQ-019` | `AC-014`, `AC-015` | `T-010`, `T-017`, `T-021`, `T-023`, `T-024`            |
| `REQ-020` | `AC-016`             | `T-001`                                                        |

### `design.md` §13 Test File Coverage

| Test File (`backend/tests/...`)                          | AC                     | Task(s)               |
| ---------------------------------------------------------- | ---------------------- | --------------------- |
| `architecture/test_import_boundaries.py`                 | `AC-001`, `AC-002` | `T-001`, `T-002`  |
| `architecture/test_synthetic_market_xx.py`               | `AC-003`             | `T-007b`, `T-025` |
| `unit/test_market_profile_loader.py`                     | `AC-004`, `AC-005` | `T-005`             |
| `integration/test_markets_api.py`                        | `AC-006`             | `T-024`             |
| `unit/test_market_adapters.py`                           | `AC-007`             | `T-007`             |
| `integration/test_chain_snapshots_pit.py`                | `AC-008`             | `T-013`             |
| `integration/test_corporate_events_and_dividends_pit.py` | `AC-008`             | `T-013`             |
| `integration/test_pit_immutability_and_lifecycle.py`     | `AC-009`             | `T-012`             |
| `integration/test_outbox_atomicity.py`                   | `AC-010`             | `T-014`             |
| `integration/test_outbox_relay.py`                       | `AC-011`             | `T-015`, `T-016`  |
| `integration/test_insert_only_grants.py`                 | `AC-012`             | `T-014`             |
| `integration/test_member_login_grants.py`                | `AC-012`             | `T-011`             |
| `integration/test_redis_cache.py`                        | `AC-013`             | `T-018`             |
| `unit/test_rate_limiter_clock.py`                        | `AC-013`             | `T-018`             |
| `contract/test_openapi_v1.py`                            | `AC-014`             | `T-024`             |
| `integration/test_health_api.py`                         | `AC-014`             | `T-024`             |
| `integration/test_partition_maintenance.py`              | `AC-015`             | `T-017`             |

## Change Log

| Version | Date       | Author                                  | Summary                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------- | ---------- | --------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0.1.0   | 2026-12-17 | Antigravity (draft for Sagar Sadavarte) | Initial TDD task breakdown (`T-001`–`T-025`) from approved `requirements.md` v0.2.0 and `design.md` v0.3.0; kept `status: Draft` per explicit user request                                                                                                                                                                                                                                                                        |
| 0.1.1   | 2026-12-17 | Antigravity (draft for Sagar Sadavarte) | Pointed to `requirements.md` v0.2.1 and removed Spec Alignment Notes 1–2; added `.github/workflows/backend-ci.yml` to `T-001` (`REQ-020`/`AC-016`); added `T-007b` (basic synthetic market `xx` test, extended in `T-025`); required `T-008` `env.py` to fail if revision `>= 0001` and `app_schema_owner` is missing; **Approved by Sagar Sadavarte on 2026-12-17**                                          |
| 0.1.2   | 2026-12-17 | Antigravity (M00a-R amendment)          | Formal review amendment (`M00a-R`): pointed to `requirements.md` `0.2.2` and `design.md` `0.3.5`; added `T-026`, `T-027`, and `T-028` covering `B-01`, `B-02`, `B-03`, `B-04`, `V-01`, `V-02`, `V-03`, `D-01/D-02/D-03`, and `OP-01`; **Approved by Sagar Sadavarte on 2026-12-17**                                                                                                                  |
| 0.1.3   | 2026-12-17 | Antigravity (M00a-R2 amendment)         | Independent review hardening (`M00a-R2`): pointed to `requirements.md` `0.2.3` and `design.md` `0.3.6`; added `T-029`–`T-034` covering `F1`–`F10` (lease-based outbox, historical partitions, lifecycle PIT, corporate actions, DB security, final verification) and migration `0006`; **Approved by Sagar Sadavarte on 2026-12-18** (`d16c6b7`)                                                               |
| 0.1.4   | 2026-12-18 | Antigravity (R2-REV amendment)          | Final targeted review corrections (`R2-REV-01`–`R2-REV-03`): pointed to `requirements.md` `0.2.4` and `design.md` `0.3.7`; added `T-035` (`AC-027`, `AC-028`) with PostgreSQL `clock_timestamp()` lease authority, injected monotonic elapsed-time measurement (no wall-clock subtraction), strict remaining-budget inequality, fixed constants, and zero-`time.sleep` deterministic tests; set `status: In Review` |
