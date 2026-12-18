---
status: Approved # Draft | In Review | Approved (Human only)
module: M00a-platform-core
owner: Sagar Sadavarte
version: 0.3.7
requirements_version: 0.2.4
approved_by: "Sagar Sadavarte"
approved_at: "2026-12-18T14:00:46-05:00"
---
# Design: `M00a-platform-core`

## 1. Context

`M00a-platform-core` is the first of five sequential platform spec units (`M00a → M00b → M00c → M00d → M00e`) for `options-copilot`. It implements [requirements.md](./requirements.md) (`v0.2.3`, `In Review`; prior baseline `v0.2.2` approved `2026-12-17`) by delivering the production-grade hexagonal Python 3.12 backend skeleton, CI-enforced `import-linter` boundary contracts, market profile loader and `enabled`/`go_live`/`regulatory_mode` gate, canonical data models and port protocols, `MarketDataAdapter` (`us` split-vendor facade + `ca`/`india` stubs), append-only point-in-time `shared.*` PostgreSQL 16 schema with lifecycle-history triggers and 3-month-ahead partitioning, `system.outbox_events` (`SKIP LOCKED` at-least-once relay with dedupe store), immutable `INSERT`-only `system.audit_log`, base `NOBYPASSRLS` DB roles, Redis cache/rate limiter, OpenTelemetry setup, and `/health/live`, `/health/ready`, `/api/v1/markets`, `/api/v1/markets/{code}` conforming to `contracts/openapi-v1.yaml`.

- **Upstream modules:** None (foundational).
- **Downstream modules:** `M00b-identity-tenancy`, `M00c-pricing`, `M00d-ai-compliance`, `M00e-infra-ci-shell`, `M01–M05`.
- **Out of scope:** Auth/tenancy (`M00b`), pricing/Greeks/IV (`M00c`), AI/compliance guardrail (`M00d`), Terraform/CI/Angular shell (`M00e`), and production US vendor ingest (blocked on [ADR-008](../../adr/ADR-008-us-vendor-contract.md)).

## 2. Architecture Fit

- **Bounded Context:** Platform Core & Canonical Market Data (shared/system infrastructure; zero vendor formats or market-code branches inside `core/`).
- **Service / Deployment Units:** `options-copilot-api` (FastAPI), `options-copilot-worker` (partition maintenance job), `options-copilot-outbox-relay` (outbox polling loop) — all sharing the single modular monolith codebase under `backend/`.
- **Architecture Alignment:** Strictly adheres to [system-context.md](../../architecture/system-context.md), [module-map.md](../../architecture/module-map.md), [layers-and-dependency-rules.md](../../architecture/layers-and-dependency-rules.md), [data-architecture.md](../../architecture/data-architecture.md), [deployment.md](../../architecture/deployment.md), and [nfrs.md](../../architecture/nfrs.md) (v0.2), plus accepted ADRs `ADR-001`–`ADR-007` and `ADR-009`.
- **Key Constraint:** `bootstrap/` is the **only** package allowed to import `adapters/`. No `RETURNING` clause may be used on `system.audit_log` or `system.outbox_events` inserts (client-generated UUIDs only).

## 3. Package & Module Structure

```text
.github/
└── workflows/
    └── backend-ci.yml                   # Minimal CI: lint-imports, ruff, mypy, pytest (testcontainers); full CI in M00e

backend/
├── pyproject.toml                       # uv deps, ruff, mypy, pytest, [tool.importlinter] contracts 1–8 (incl. 1b, 7b)
├── alembic.ini
├── migrations/
│   ├── env.py
│   └── versions/
│       ├── 0001_schemas_and_roles.py
│       ├── 0002_shared_canonical_tables.py
│       ├── 0003_system_outbox_dedupe_audit.py
│       ├── 0004_lifecycle_triggers_and_partitions.py
│       └── 0005_grants_and_permissions.py
├── src/
│   └── options_copilot/
│       ├── __init__.py
│       ├── bootstrap/                   # Composition root — ONLY package allowed to import adapters/
│       │   ├── __init__.py
│       │   ├── settings.py              # Pydantic Settings (APP_ENV, DB URLs, REDIS_URL, MARKETS_DIR, OTel)
│       │   ├── container.py             # Wires concrete adapters -> ports -> use cases
│       │   ├── api_app.py               # FastAPI factory + lifespan (loads profiles, init OTel)
│       │   ├── relay_main.py            # Outbox relay entrypoint
│       │   └── partition_job_main.py    # Partition-maintenance CLI/job entrypoint
│       ├── core/                        # Framework- and market-agnostic domain core
│       │   ├── __init__.py
│       │   ├── canonical/               # Immutable dataclasses & enums (zero vendor fields)
│       │   │   ├── __init__.py
│       │   │   ├── enums.py             # OptionType, ExerciseStyle, SettlementType, SettlementTiming, IvStatus, UnderlyingStatus, EventStatus, DividendStatus, CorporateActionType, AuditCategory
│       │   │   └── models.py            # Underlying, UnderlyingBar, OptionContract, ChainSnapshot, CorporateAction, CorporateEvent, Dividend, RiskFreeRatePoint, OutboxEvent, AuditEntry
│       │   ├── ports/                   # Typing Protocol interfaces (Section 4)
│       │   │   ├── __init__.py
│       │   │   ├── clock.py
│       │   │   ├── cache.py
│       │   │   ├── market_data.py
│       │   │   ├── persistence.py
│       │   │   └── messaging.py
│       │   ├── config/                  # MarketProfile model, loader, gate (ONLY core subpackage permitted to import yaml/jsonschema & perform startup-only file I/O; enforced by contract 1b)
│       │   │   ├── __init__.py
│       │   │   ├── market_profile.py
│       │   │   ├── loader.py
│       │   │   └── gate.py
│       │   ├── errors.py                # MarketProfileValidationError, MarketUnavailableError, etc.
│       │   └── pricing/                 # Empty skeleton package (implemented in M00c)
│       │       └── __init__.py
│       ├── engines/                     # Empty skeleton package (implemented in M01+)
│       │   └── __init__.py
│       ├── compliance/                  # Empty skeleton package (implemented in M00d)
│       │   └── __init__.py
│       ├── ai/                          # Empty skeleton package (implemented in M00d)
│       │   └── __init__.py
│       ├── application/                 # Use-case orchestration (depends only on core/)
│       │   ├── __init__.py
│       │   ├── markets.py               # ListMarketsUseCase, GetMarketUseCase
│       │   ├── health.py                # ReadinessCheckUseCase
│       │   ├── outbox_relay.py          # OutboxRelayService (claim, publish, mark, backoff, DLQ)
│       │   └── partitions.py            # PartitionMaintenanceUseCase
│       ├── adapters/                    # Concrete infra/vendor implementations (imports core/ only)
│       │   ├── __init__.py
│       │   ├── clock.py                 # SystemClock (UTC)
│       │   ├── markets/
│       │   │   ├── __init__.py
│       │   │   ├── us/                  # UsMarketDataAdapter (split-vendor facade) + fixture sub-client
│       │   │   ├── ca/                  # CaMarketDataAdapter (stub -> NotImplementedError)
│       │   │   └── india/               # IndiaMarketDataAdapter (stub -> NotImplementedError; market_code="in")
│       │   ├── persistence/
│       │   │   ├── __init__.py
│       │   │   ├── engine.py            # Async SQLAlchemy 2.x + asyncpg engine factory (end-to-end async)
│       │   │   ├── uow.py               # AsyncSqlAlchemyUnitOfWork
│       │   │   ├── market_data_repo.py  # PostgresMarketDataRepository (DISTINCT ON as_of reads)
│       │   │   ├── outbox_repo.py       # PostgresOutboxRepository (no RETURNING, SKIP LOCKED)
│       │   │   ├── audit_repo.py        # PostgresAuditLogRepository (no RETURNING)
│       │   │   └── partition_repo.py    # PostgresPartitionMaintainer
│       │   ├── cache/
│       │   │   ├── __init__.py
│       │   │   └── redis_adapter.py     # RedisCache, RedisRateLimiter
│       │   ├── messaging/
│       │   │   ├── __init__.py
│       │   │   └── noop_publisher.py    # In-process / logging publisher (Kafka is scale-later)
│       │   └── observability/
│       │       ├── __init__.py
│       │       └── otel.py              # OTel TracerProvider, MeterProvider, JSON logging
│       └── api/                         # FastAPI routers, DTOs, error handlers (no adapters import)
│           ├── __init__.py
│           ├── schemas.py               # Pydantic DTOs matching contracts/openapi-v1.yaml
│           ├── dependencies.py          # FastAPI Depends placeholders wired by bootstrap/
│           ├── routes_health.py         # GET /health/live, GET /health/ready
│           └── routes_markets.py        # GET /api/v1/markets, GET /api/v1/markets/{code}
└── tests/
    ├── architecture/                    # Contracts 9 & 10 + negative import-linter check
    ├── unit/
    ├── integration/                     # testcontainers Postgres 16 + Redis
    └── contract/                        # OpenAPI v1 validation
```

## 4. Port Signatures (`core/ports/`)

All I/O ports are **`async` end-to-end** (backed by `sqlalchemy[asyncio]` + `asyncpg` and `redis.asyncio`) and use `typing.Protocol` (no concrete infra imports). Every timestamp is timezone-aware UTC `datetime`. **Every historical read port accepts `cutoff: datetime` and returns canonical types**; live/latest chain access is split into an explicit `get_latest_chain()`.

```python
# core/ports/clock.py
from datetime import date, datetime
from typing import Protocol

class Clock(Protocol):
    def now_utc(self) -> datetime: ...
    def today_utc(self) -> date: ...

# core/ports/cache.py
class CachePort(Protocol):
    async def get(self, key: str) -> bytes | None: ...
    async def set(self, key: str, value: bytes, ttl_seconds: int) -> None: ...
    async def delete(self, key: str) -> None: ...
    async def ping(self) -> bool: ...

class RateLimiterPort(Protocol):
    async def allow(self, key: str, limit: int, window_seconds: int) -> bool: ...

# core/ports/market_data.py
from collections.abc import Sequence
from options_copilot.core.canonical.models import (
    ChainSnapshot, CorporateAction, CorporateEvent, Dividend,
    OptionContract, RiskFreeRatePoint, Underlying, UnderlyingBar,
)

class MarketDataAdapter(Protocol):
    @property
    def market_code(self) -> str: ...
    # Point-in-time ticker resolution
    async def resolve_underlying(self, market_code: str, ticker: str, as_of_date: date, cutoff: datetime) -> Underlying: ...
    # Explicit latest/live (delayed) chain — keeps ticker, no cutoff
    async def get_latest_chain(self, underlying_ticker: str) -> Sequence[ChainSnapshot]: ...
    # Historical / point-in-time reads — every method requires cutoff; underlying-scoped methods take underlying_id: UUID
    async def get_history(self, underlying_id: UUID, as_of_date: date, cutoff: datetime) -> Sequence[ChainSnapshot]: ...
    async def get_underlying_history(self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime) -> Sequence[UnderlyingBar]: ...
    async def get_calendar(self, start_date: date, end_date: date, cutoff: datetime) -> Sequence[date]: ...
    async def get_risk_free_curve(self, as_of_date: date, cutoff: datetime) -> Sequence[RiskFreeRatePoint]: ...
    async def get_corporate_events(self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime) -> Sequence[CorporateEvent]: ...
    async def get_corporate_actions(self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime) -> Sequence[CorporateAction]: ...
    async def get_dividends(self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime) -> Sequence[Dividend]: ...

# core/ports/persistence.py
from uuid import UUID
from options_copilot.core.canonical.models import AuditEntry, OutboxEvent

class MarketDataRepository(Protocol):
    async def insert_underlying(self, underlying: Underlying) -> None: ...
    async def insert_contract(self, contract: OptionContract) -> None: ...
    async def append_chain_snapshots(self, snapshots: Sequence[ChainSnapshot]) -> None: ...
    async def get_chain_snapshots_as_of(self, market_code: str, as_of_date: date, cutoff: datetime) -> Sequence[ChainSnapshot]: ...
    async def get_corporate_events_as_of(self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime) -> Sequence[CorporateEvent]: ...
    async def get_dividends_as_of(self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime) -> Sequence[Dividend]: ...
    async def append_corporate_actions(self, actions: Sequence[CorporateAction]) -> None: ...
    async def get_corporate_actions_as_of(self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime) -> Sequence[CorporateAction]: ...
    async def append_risk_free_curve(self, points: Sequence[RiskFreeRatePoint]) -> None: ...
    async def get_risk_free_curve_as_of(self, market_code: str, as_of_date: date, cutoff: datetime) -> Sequence[RiskFreeRatePoint]: ...
    async def ping(self) -> bool: ...

class OutboxRepository(Protocol):
    """INSERT-only for app_api/app_worker: uses client-generated event_id, NEVER SQL RETURNING."""
    async def add(self, event: OutboxEvent) -> UUID: ...
    async def claim_pending(self, now_utc: datetime, batch_size: int) -> Sequence[OutboxEvent]: ...
    async def mark_published(self, event_id: UUID, published_at_utc: datetime) -> None: ...
    async def mark_retry(self, event_id: UUID, attempts: int, next_attempt_at_utc: datetime, last_error: str) -> None: ...
    async def mark_dead_letter(self, event_id: UUID, attempts: int, last_error: str) -> None: ...

class AuditLogRepository(Protocol):
    """INSERT-only for app_api/app_worker/app_relay: uses client-generated audit_id, NEVER SQL RETURNING."""
    async def append(self, entry: AuditEntry) -> UUID: ...

class DedupeRepository(Protocol):
    async def try_record_processed(self, event_id: UUID, consumer_name: str, processed_at_utc: datetime) -> bool:
        """Returns True if newly recorded; False if already processed (idempotent duplicate)."""
        ...

class PartitionMaintainer(Protocol):
    async def ensure_future_partitions(self, ref_date: date, months_ahead: int = 3) -> list[str]: ...
    async def count_future_partitions(self, table_schema: str, table_name: str, ref_date: date) -> int: ...

class UnitOfWork(Protocol):
    async def __aenter__(self) -> "UnitOfWork": ...
    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...

# core/ports/messaging.py
class EventPublisher(Protocol):
    async def publish(self, event: OutboxEvent) -> None: ...
```

## 5. Sequence Diagrams

### 5.1 Point-in-Time `as_of` Read (`DISTINCT ON`)

```mermaid
sequenceDiagram
  autonumber
  participant Caller as Use Case / Caller
  participant Repo as PostgresMarketDataRepository
  participant PG as PostgreSQL 16 (shared.chain_snapshots)

  Caller->>Repo: get_chain_snapshots_as_of(market_code="us", as_of_date=2025-01-15, cutoff=2025-01-15T22:00Z)
  Repo->>PG: SELECT DISTINCT ON (contract_id, as_of_date) *<br/>FROM shared.chain_snapshots<br/>WHERE market_code = 'us' AND as_of_date = '2025-01-15'<br/>AND known_at_ts_utc <= '2025-01-15T22:00Z'<br/>ORDER BY contract_id, as_of_date, known_at_ts_utc DESC
  Note over PG: Partition pruning hits chain_snapshots_2025_01 only.<br/>Excludes rev2 (known_at = 2025-01-16T12:00Z).
  PG-->>Repo: rev1 (close=5.00, known_at=2025-01-15T21:00Z)
  Repo-->>Caller: Sequence[ChainSnapshot] (canonical, immutable)
```

### 5.2 Outbox Relay Loop (At-Least-Once, Crash Recovery & Dead-Letter)

```mermaid
sequenceDiagram
  autonumber
  participant Relay as OutboxRelayService (app_relay)
  participant PG as PostgreSQL (system.outbox_events)
  participant Pub as EventPublisher
  participant Consumer as Idempotent Consumer
  participant Dedupe as system.processed_events
  participant Audit as system.audit_log

  Relay->>PG: BEGIN; SELECT ... WHERE status='PENDING' AND next_attempt_at_utc <= now<br/>ORDER BY occurred_at_utc ASC FOR UPDATE SKIP LOCKED LIMIT batch_size
  PG-->>Relay: [event (event_id=E1, attempts=0)]
  Relay->>Pub: publish(E1)
  Pub->>Consumer: deliver(E1)
  Consumer->>Dedupe: INSERT (E1, consumer_name) ON CONFLICT DO NOTHING
  alt First delivery
    Dedupe-->>Consumer: inserted (rowcount=1)
    Consumer->>Consumer: apply side effect
  else Duplicate (e.g. after prior relay crash before mark)
    Dedupe-->>Consumer: conflict (rowcount=0) -> no-op
  end

  alt publish() succeeded & relay healthy
    Relay->>PG: UPDATE status='PUBLISHED', published_at_utc=now WHERE event_id=E1; COMMIT
  else Relay crashes before UPDATE/COMMIT
    Note over PG: Tx rolls back; row lock released; status stays PENDING.<br/>Next poll redelivers E1 -> Dedupe prevents duplicate side effect.
  else publish() raised exception
    alt attempts + 1 < max_attempts
      Relay->>PG: UPDATE attempts=attempts+1, next_attempt_at_utc=now+backoff, last_error=err; COMMIT
    else attempts + 1 >= max_attempts
      Relay->>PG: UPDATE status='DEAD_LETTER', attempts=attempts+1, last_error=err
      Relay->>Audit: INSERT (client_uuid, 'OUTBOX_DEAD_LETTER', E1) -- NO RETURNING
      Relay->>PG: COMMIT
    end
  end
```

## 6. Market Profile Loader & Gate Flow

```mermaid
flowchart TD
  Start["Startup: MarketProfileLoader.load_all(dir)"] --> Glob["Read *.yaml (excluding fixtures/)"]
  Glob --> Parse["Parse YAML + validate against market-profile.schema.json"]
  Parse -->|Invalid| Fail["Raise MarketProfileValidationError -> Abort startup"]
  Parse -->|Valid| CodeCheck{"market_code == filename stem?"}
  CodeCheck -->|No| Fail
  CodeCheck -->|Yes| RegexCheck{"All compliance & ticker regexes compile?"}
  RegexCheck -->|No| Fail
  RegexCheck -->|Yes| GoLiveCheck{"go_live == true?"}
  GoLiveCheck -->|Yes| EnabledAndLegal{"enabled == true AND\nlegal_review_status == 'approved' AND\nzero 'TODO-legal' in compliance_profile?"}
  EnabledAndLegal -->|No| Fail
  EnabledAndLegal -->|Yes| Store["Store immutable MarketProfile in registry"]
  GoLiveCheck -->|No| Store

  Req["Runtime: GET /api/v1/markets/{code}"] --> Exists{"Profile exists?"}
  Exists -->|No| NotFound["Return identical 404 Not Found"]
  Exists -->|Yes| IsEnabled{"enabled == true?"}
  IsEnabled -->|No| NotFound
  IsEnabled -->|Yes| IsProd{"APP_ENV == 'prod'?"}
  IsProd -->|No| Ok["Return 200 OK (public metadata)"]
  IsProd -->|Yes| IsLive{"go_live == true?"}
  IsLive -->|No| NotFound
  IsLive -->|Yes| Ok
```

- **Environment visibility (`APP_ENV`):** `staging` follows `dev` visibility rules (`go_live: false` is allowed while `enabled: true`), per [deployment.md](../../architecture/deployment.md). Only `prod` requires `go_live: true` (and `effective_date <=` market-local date). Unknown or empty `APP_ENV` values fail closed with `ConfigurationError`.
- **Readiness gate (`GET /health/ready`):** Returns `503 Service Unavailable` if any of:
  1. `db.ping()` fails,
  2. `redis.ping()` fails,
  3. market profile registry is unloaded,
  4. `count_future_partitions('shared', 'chain_snapshots', today) < 2` OR `count_future_partitions('system', 'audit_log', today) < 2`,
  5. `APP_ENV == "prod"` AND `len(live_markets) == 0`.

## 7. APIs / OpenAPI v1 Contract (`contracts/openapi-v1.yaml`)

```yaml
openapi: 3.1.0
info:
  title: Options Copilot API
  version: 1.0.0
  description: Platform core endpoints (M00a). Analytics and education only.
paths:
  /health/live:
    get:
      operationId: healthLive
      summary: Liveness probe
      responses:
        "200":
          description: Process is alive
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/HealthStatus"
  /health/ready:
    get:
      operationId: healthReady
      summary: Readiness probe (DB, Redis, profiles, >=2 future partitions, >=1 live market in prod)
      responses:
        "200":
          description: Ready to serve traffic
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/ReadinessStatus"
        "503":
          description: Dependency or gate unhealthy
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/ReadinessStatus"
  /api/v1/markets:
    get:
      operationId: listMarkets
      summary: List available markets (enabled; in prod, enabled and go_live)
      responses:
        "200":
          description: Available markets
          content:
            application/json:
              schema:
                type: object
                additionalProperties: false
                required: [markets]
                properties:
                  markets:
                    type: array
                    items:
                      $ref: "#/components/schemas/MarketSummary"
  /api/v1/markets/{code}:
    get:
      operationId: getMarket
      summary: Get single market metadata (identical 404 for unknown, disabled, or non-live in prod)
      parameters:
        - name: code
          in: path
          required: true
          schema:
            type: string
            pattern: "^[a-z]{2,4}$"
      responses:
        "200":
          description: Market metadata
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/MarketSummary"
        "404":
          description: Market not found (identical for unknown, disabled, or non-live in prod)
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/ErrorResponse"
        "422":
          description: Syntactically invalid market code (does not match ^[a-z]{2,4}$)
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/ErrorResponse"
              example:
                code: INVALID_MARKET_CODE
                message: Invalid market code.
components:
  schemas:
    HealthStatus:
      type: object
      additionalProperties: false
      required: [status]
      properties:
        status: { type: string, enum: [ok] }
    ReadinessStatus:
      type: object
      additionalProperties: false
      required: [status, checks]
      properties:
        status: { type: string, enum: [ready, not_ready] }
        checks:
          type: object
          additionalProperties: false
          required: [database, redis, market_profiles, partitions, live_markets]
          properties:
            database: { type: boolean }
            redis: { type: boolean }
            market_profiles: { type: boolean }
            partitions: { type: boolean }
            live_markets: { type: boolean }
    MarketSummary:
      type: object
      additionalProperties: false
      required:
        - market_code
        - name
        - profile_version
        - effective_date
        - currency
        - timezone
        - trading_calendar
        - regulatory_mode
        - data_delay_mode
        - allowed_features
      properties:
        market_code: { type: string }
        name: { type: string }
        profile_version: { type: string }
        effective_date: { type: string, format: date }
        currency: { type: string }
        timezone: { type: string }
        trading_calendar: { type: string }
        regulatory_mode: { type: string, enum: [education_only, licensed_ra_ia] }
        data_delay_mode: { type: string, enum: [realtime, delayed, eod, lagged_education] }
        allowed_features:
          type: object
          additionalProperties: { type: boolean }
    ErrorResponse:
      type: object
      additionalProperties: false
      required: [code, message]
      properties:
        code: { type: string, example: MARKET_NOT_FOUND }
        message: { type: string, example: Market not found. }
```

## 8. Alembic Migration Plan & Exact DDL

All migrations run asynchronously via `async_engine_from_config` + `connection.run_sync(...)` (`asyncpg`). **`migrations/env.py` executes `SET ROLE app_schema_owner;` before running migrations** (after `0001` ensures `app_schema_owner` exists, and before `0002`+) so every table, sequence, and function created in `shared` and `system` is owned by `app_schema_owner` and automatically triggers `ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner`. Runtime group roles (`app_api`, `app_worker`, `app_relay`) are created **`NOLOGIN INHERIT NOBYPASSRLS`** with **zero passwords in SQL**.

> **Login membership (`M00e`):** In `M00e`, Terraform provisions per-workload login identities (Azure Managed Identities or Key Vault-backed `LOGIN INHERIT` roles: `svc_api_login`, `svc_worker_login`, `svc_relay_login`) and grants each membership in its corresponding group role (`GRANT app_api TO svc_api_login;`). Because both the group role and login role have `INHERIT`, application code connects directly as the login identity and **never** uses `SET ROLE`.

### Migration `0001_schemas_and_roles.py`

```sql
CREATE SCHEMA IF NOT EXISTS shared;
CREATE SCHEMA IF NOT EXISTS system;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA shared FROM PUBLIC;
REVOKE ALL ON SCHEMA system FROM PUBLIC;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_schema_owner') THEN
    CREATE ROLE app_schema_owner NOLOGIN NOINHERIT NOBYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_api') THEN
    CREATE ROLE app_api NOLOGIN INHERIT NOBYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_worker') THEN
    CREATE ROLE app_worker NOLOGIN INHERIT NOBYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_relay') THEN
    CREATE ROLE app_relay NOLOGIN INHERIT NOBYPASSRLS;
  END IF;
END $$;

ALTER SCHEMA shared OWNER TO app_schema_owner;
ALTER SCHEMA system OWNER TO app_schema_owner;

-- Documentation / reference defaults on the NOLOGIN group role (NOTE: PostgreSQL does NOT
-- inherit ALTER ROLE ... SET settings onto member login roles; M00e MUST apply these same
-- ALTER ROLE settings to svc_relay_login, AND the relay enforces SET LOCAL in every claim tx).
ALTER ROLE app_relay SET lock_timeout = '10s';
ALTER ROLE app_relay SET statement_timeout = '10s';
ALTER ROLE app_relay SET idle_in_transaction_session_timeout = '15s';
```

### Migration `0002_shared_canonical_tables.py`

```sql
-- 1. Reference entities (lifecycle-column-only UPDATE via grant + trigger)
CREATE TABLE shared.underlyings (
  underlying_id        UUID PRIMARY KEY,
  market_code          TEXT NOT NULL,
  ticker               TEXT NOT NULL,
  instrument_class     TEXT NOT NULL CHECK (instrument_class IN ('equity', 'etf', 'index')),
  currency             CHAR(3) NOT NULL,
  status               TEXT NOT NULL CHECK (status IN ('active', 'delisted', 'merged', 'renamed')),
  effective_start_date DATE NOT NULL,
  effective_end_date   DATE NULL,
  predecessor_id       UUID NULL REFERENCES shared.underlyings(underlying_id),
  known_at_ts_utc      TIMESTAMPTZ NOT NULL,
  UNIQUE (market_code, ticker, effective_start_date)
);

CREATE TABLE shared.underlyings_lifecycle_history (
  history_id           UUID PRIMARY KEY,
  underlying_id        UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
  old_status           TEXT NOT NULL,
  new_status           TEXT NOT NULL,
  old_effective_end    DATE NULL,
  new_effective_end    DATE NULL,
  old_predecessor_id   UUID NULL,
  new_predecessor_id   UUID NULL,
  old_known_at_ts_utc  TIMESTAMPTZ NOT NULL,
  new_known_at_ts_utc  TIMESTAMPTZ NOT NULL,
  recorded_at_ts_utc   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE shared.option_contracts (
  contract_id          TEXT PRIMARY KEY,
  underlying_id        UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
  market_code          TEXT NOT NULL,
  option_type          TEXT NOT NULL CHECK (option_type IN ('call', 'put')),
  strike               NUMERIC(14, 4) NOT NULL CHECK (strike > 0),
  expiry_date          DATE NOT NULL,
  exercise_style       TEXT NOT NULL CHECK (exercise_style IN ('american', 'european')),
  settlement_type      TEXT NOT NULL CHECK (settlement_type IN ('cash', 'physical')),
  settlement_timing    TEXT NOT NULL CHECK (settlement_timing IN ('AM', 'PM')),
  multiplier           NUMERIC(12, 4) NOT NULL CHECK (multiplier > 0),
  status               TEXT NOT NULL CHECK (status IN ('active', 'expired', 'adjusted', 'delisted')),
  is_standard          BOOLEAN NOT NULL DEFAULT TRUE,
  known_at_ts_utc      TIMESTAMPTZ NOT NULL
);

CREATE TABLE shared.option_contracts_lifecycle_history (
  history_id           UUID PRIMARY KEY,
  contract_id          TEXT NOT NULL REFERENCES shared.option_contracts(contract_id),
  old_status           TEXT NOT NULL,
  new_status           TEXT NOT NULL,
  old_is_standard      BOOLEAN NOT NULL,
  new_is_standard      BOOLEAN NOT NULL,
  old_known_at_ts_utc  TIMESTAMPTZ NOT NULL,
  new_known_at_ts_utc  TIMESTAMPTZ NOT NULL,
  recorded_at_ts_utc   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. Five append-only PIT tables (all carry known_at_ts_utc + UNIQUE(natural_key, known_at_ts_utc))
CREATE TABLE shared.chain_snapshots (
  snapshot_id           UUID NOT NULL,
  contract_id           TEXT NOT NULL REFERENCES shared.option_contracts(contract_id),
  underlying_id         UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
  market_code           TEXT NOT NULL,
  as_of_date            DATE NOT NULL,
  as_of_ts_utc          TIMESTAMPTZ NOT NULL,
  known_at_ts_utc       TIMESTAMPTZ NOT NULL,
  bid                   NUMERIC(14, 6) NULL,
  ask                   NUMERIC(14, 6) NULL,
  last                  NUMERIC(14, 6) NULL,
  close                 NUMERIC(14, 6) NULL,
  mark                  NUMERIC(14, 6) NULL,
  volume                BIGINT NULL CHECK (volume >= 0),
  open_interest         BIGINT NULL CHECK (open_interest >= 0),
  underlying_price      NUMERIC(14, 6) NOT NULL CHECK (underlying_price > 0),
  iv                    NUMERIC(10, 6) NULL,
  iv_status             TEXT NOT NULL CHECK (iv_status IN ('PENDING', 'VALID', 'INVALID', 'BELOW_INTRINSIC', 'NO_CONVERGENCE')),
  delta                 NUMERIC(10, 6) NULL,
  gamma                 NUMERIC(12, 8) NULL,
  theta                 NUMERIC(12, 6) NULL,
  vega                  NUMERIC(12, 6) NULL,
  rho                   NUMERIC(12, 6) NULL,
  pricing_model_version TEXT NULL,
  data_source           TEXT NOT NULL,
  delay_minutes         INTEGER NOT NULL CHECK (delay_minutes >= 0),
  market_data_hash      TEXT NOT NULL,
  PRIMARY KEY (snapshot_id, as_of_date),
  UNIQUE (contract_id, as_of_date, known_at_ts_utc)
) PARTITION BY RANGE (as_of_date);

CREATE INDEX idx_chain_snapshots_mkt_und_date
  ON shared.chain_snapshots (market_code, underlying_id, as_of_date);
CREATE INDEX idx_chain_snapshots_contract_date_known
  ON shared.chain_snapshots (contract_id, as_of_date, known_at_ts_utc DESC);

CREATE TABLE shared.corporate_actions (
  action_id          UUID PRIMARY KEY,
  underlying_id      UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
  market_code        TEXT NOT NULL,
  action_type        TEXT NOT NULL,
  effective_date     DATE NOT NULL,
  ratio_numerator    NUMERIC(18, 6) NULL,
  ratio_denominator  NUMERIC(18, 6) NULL,
  details            JSONB NOT NULL DEFAULT '{}'::jsonb,
  known_at_ts_utc    TIMESTAMPTZ NOT NULL,
  UNIQUE (underlying_id, action_type, effective_date, known_at_ts_utc)
);

CREATE TABLE shared.corporate_events (
  event_id           UUID PRIMARY KEY,
  underlying_id      UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
  market_code        TEXT NOT NULL,
  event_type         TEXT NOT NULL CHECK (event_type IN ('earnings', 'ex_dividend')),
  fiscal_period      TEXT NOT NULL,           -- e.g. '2026Q1'; stable key so event_date revisions never create duplicate keys
  event_date         DATE NOT NULL,           -- revisable across append-only revisions
  status             TEXT NOT NULL CHECK (status IN ('scheduled', 'confirmed', 'cancelled')),
  timing             TEXT NULL CHECK (timing IN ('BMO', 'AMC', 'INTRADAY', 'UNKNOWN')),
  details            JSONB NOT NULL DEFAULT '{}'::jsonb,
  known_at_ts_utc    TIMESTAMPTZ NOT NULL,
  UNIQUE (underlying_id, event_type, fiscal_period, known_at_ts_utc)
);

CREATE TABLE shared.dividends (
  dividend_id        UUID PRIMARY KEY,
  underlying_id      UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
  market_code        TEXT NOT NULL,
  declaration_id     TEXT NOT NULL,           -- stable key without ex_date drift (vendor declaration ID or canonical '<type>:<period>')
  ex_date            DATE NOT NULL,           -- revisable across append-only revisions
  dividend_type      TEXT NOT NULL CHECK (dividend_type IN ('regular', 'special')),
  status             TEXT NOT NULL CHECK (status IN ('declared', 'cancelled')),
  pay_date           DATE NULL,
  amount             NUMERIC(14, 6) NOT NULL CHECK (amount >= 0),
  currency           CHAR(3) NOT NULL,
  known_at_ts_utc    TIMESTAMPTZ NOT NULL,
  UNIQUE (underlying_id, declaration_id, known_at_ts_utc)
);

CREATE TABLE shared.risk_free_curves (
  curve_point_id       UUID PRIMARY KEY,
  market_code          TEXT NOT NULL,
  as_of_date           DATE NOT NULL,
  tenor                TEXT NOT NULL,
  rate                 NUMERIC(10, 6) NOT NULL,
  source               TEXT NOT NULL,
  day_count_convention TEXT NOT NULL CHECK (day_count_convention IN ('ACT/365F', 'ACT/360', 'ACT/ACT', 'ACT/252')),
  known_at_ts_utc      TIMESTAMPTZ NOT NULL,
  UNIQUE (market_code, as_of_date, tenor, source, known_at_ts_utc)
);
```

### Migration `0003_system_outbox_dedupe_audit.py`

```sql
CREATE TABLE system.outbox_events (
  event_id            UUID PRIMARY KEY,
  tenant_id           UUID NULL,
  aggregate_type      TEXT NOT NULL,
  aggregate_id        TEXT NOT NULL,
  event_type          TEXT NOT NULL,
  event_version       INTEGER NOT NULL CHECK (event_version >= 1),
  payload             JSONB NOT NULL,
  headers             JSONB NOT NULL DEFAULT '{}'::jsonb,
  occurred_at_utc     TIMESTAMPTZ NOT NULL,
  status              TEXT NOT NULL CHECK (status IN ('PENDING', 'PUBLISHED', 'DEAD_LETTER')),
  attempts            INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  next_attempt_at_utc TIMESTAMPTZ NOT NULL,
  published_at_utc    TIMESTAMPTZ NULL,
  last_error          TEXT NULL
);

CREATE INDEX idx_outbox_pending_poll
  ON system.outbox_events (next_attempt_at_utc, occurred_at_utc)
  WHERE status = 'PENDING';

CREATE TABLE system.processed_events (
  event_id          UUID NOT NULL,
  consumer_name     TEXT NOT NULL,
  processed_at_utc  TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (event_id, consumer_name)
);

CREATE TABLE system.audit_log (
  audit_id                UUID NOT NULL,
  timestamp_utc           TIMESTAMPTZ NOT NULL,
  category                TEXT NOT NULL,
  tenant_id               UUID NULL,
  user_sub                TEXT NULL,
  correlation_id          TEXT NULL,
  market_code             TEXT NULL,
  profile_version         TEXT NULL,
  feature_version         TEXT NULL,
  agent_name              TEXT NULL,
  provider                TEXT NULL,
  model_id                TEXT NULL,
  model_version           TEXT NULL,
  provider_request_id     TEXT NULL,
  prompt_template_id      TEXT NULL,
  prompt_version          TEXT NULL,
  prompt_hash             TEXT NULL,
  rubric_version          TEXT NULL,
  deterministic_input_ref TEXT NULL,
  output_hash             TEXT NULL,
  verdict                 TEXT NULL,
  triggered_rules         JSONB NULL,
  usage_tokens            JSONB NULL,
  latency_ms              INTEGER NULL,
  status                  TEXT NULL,
  details                 JSONB NOT NULL DEFAULT '{}'::jsonb,
  PRIMARY KEY (audit_id, timestamp_utc)
) PARTITION BY RANGE (timestamp_utc);

CREATE INDEX idx_audit_log_feature_version
  ON system.audit_log (feature_version)
  WHERE feature_version IS NOT NULL;
```

### Migration `0004_lifecycle_triggers_and_partitions.py`

*(PostgreSQL 16 includes `pg_catalog.gen_random_uuid()` natively — **`pgcrypto` is dropped**. All `SECURITY DEFINER` functions put `pg_catalog` **first** in `search_path` and are owned by the `NOLOGIN` role `app_schema_owner`.)*

```sql
-- 1. Underlying lifecycle trigger (rejects non-increasing known_at_ts_utc & records history)
CREATE OR REPLACE FUNCTION shared.trg_underlyings_lifecycle()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, shared
AS $$
BEGIN
  IF NEW.known_at_ts_utc IS NULL OR NEW.known_at_ts_utc <= OLD.known_at_ts_utc THEN
    RAISE EXCEPTION 'known_at_ts_utc must strictly increase on lifecycle update (old=%, new=%)',
      OLD.known_at_ts_utc, NEW.known_at_ts_utc
      USING ERRCODE = '23514';
  END IF;

  INSERT INTO shared.underlyings_lifecycle_history (
    history_id, underlying_id,
    old_status, new_status,
    old_effective_end, new_effective_end,
    old_predecessor_id, new_predecessor_id,
    old_known_at_ts_utc, new_known_at_ts_utc
  ) VALUES (
    pg_catalog.gen_random_uuid(), OLD.underlying_id,
    OLD.status, NEW.status,
    OLD.effective_end_date, NEW.effective_end_date,
    OLD.predecessor_id, NEW.predecessor_id,
    OLD.known_at_ts_utc, NEW.known_at_ts_utc
  );
  RETURN NEW;
END $$;

ALTER FUNCTION shared.trg_underlyings_lifecycle() OWNER TO app_schema_owner;

CREATE TRIGGER underlyings_lifecycle_audit
  BEFORE UPDATE ON shared.underlyings
  FOR EACH ROW
  EXECUTE FUNCTION shared.trg_underlyings_lifecycle();

-- 2. Option contract lifecycle trigger
CREATE OR REPLACE FUNCTION shared.trg_option_contracts_lifecycle()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, shared
AS $$
BEGIN
  IF NEW.known_at_ts_utc IS NULL OR NEW.known_at_ts_utc <= OLD.known_at_ts_utc THEN
    RAISE EXCEPTION 'known_at_ts_utc must strictly increase on lifecycle update (old=%, new=%)',
      OLD.known_at_ts_utc, NEW.known_at_ts_utc
      USING ERRCODE = '23514';
  END IF;

  INSERT INTO shared.option_contracts_lifecycle_history (
    history_id, contract_id,
    old_status, new_status,
    old_is_standard, new_is_standard,
    old_known_at_ts_utc, new_known_at_ts_utc
  ) VALUES (
    pg_catalog.gen_random_uuid(), OLD.contract_id,
    OLD.status, NEW.status,
    OLD.is_standard, NEW.is_standard,
    OLD.known_at_ts_utc, NEW.known_at_ts_utc
  );
  RETURN NEW;
END $$;

ALTER FUNCTION shared.trg_option_contracts_lifecycle() OWNER TO app_schema_owner;

CREATE TRIGGER option_contracts_lifecycle_audit
  BEFORE UPDATE ON shared.option_contracts
  FOR EACH ROW
  EXECUTE FUNCTION shared.trg_option_contracts_lifecycle();

-- 3. Idempotent monthly partition maintenance (current month + months_ahead)
CREATE OR REPLACE FUNCTION system.ensure_monthly_partitions(ref_date DATE, months_ahead INT DEFAULT 3)
RETURNS TEXT[]
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, system, shared
AS $$
DECLARE
  i INT;
  m_start DATE;
  m_end DATE;
  suffix TEXT;
  p_chain TEXT;
  p_audit TEXT;
  created TEXT[] := ARRAY[]::TEXT[];
BEGIN
  FOR i IN 0..months_ahead LOOP
    m_start := (date_trunc('month', ref_date)::date + make_interval(months => i))::date;
    m_end   := (m_start + INTERVAL '1 month')::date;
    suffix  := to_char(m_start, 'YYYY_MM');

    p_chain := format('chain_snapshots_%s', suffix);
    IF to_regclass(format('shared.%I', p_chain)) IS NULL THEN
      EXECUTE format(
        'CREATE TABLE shared.%I PARTITION OF shared.chain_snapshots FOR VALUES FROM (%L) TO (%L)',
        p_chain, m_start, m_end
      );
      created := array_append(created, 'shared.' || p_chain);
    END IF;

    p_audit := format('audit_log_%s', suffix);
    IF to_regclass(format('system.%I', p_audit)) IS NULL THEN
      EXECUTE format(
        'CREATE TABLE system.%I PARTITION OF system.audit_log FOR VALUES FROM (%L) TO (%L)',
        p_audit, (m_start::timestamp AT TIME ZONE 'UTC'), (m_end::timestamp AT TIME ZONE 'UTC')
      );
      created := array_append(created, 'system.' || p_audit);
    END IF;
  END LOOP;
  RETURN created;
END $$;

-- Seed initial partitions at migration time
SELECT system.ensure_monthly_partitions(CURRENT_DATE, 3);
```

### Migration `0005_grants_and_permissions.py`

```sql
-- Schema usage
GRANT USAGE ON SCHEMA shared TO app_api, app_worker;
GRANT USAGE ON SCHEMA system TO app_api, app_worker, app_relay;

-- shared.* for app_api (read-only)
GRANT SELECT ON ALL TABLES IN SCHEMA shared TO app_api;

-- shared.* for app_worker: SELECT + INSERT on all 5 PIT tables (NO UPDATE, NO DELETE)
GRANT SELECT, INSERT ON
  shared.chain_snapshots,
  shared.corporate_actions,
  shared.corporate_events,
  shared.dividends,
  shared.risk_free_curves
TO app_worker;

-- shared.* reference entities: column-level UPDATE on lifecycle columns ONLY
GRANT SELECT, INSERT ON shared.underlyings TO app_worker;
GRANT UPDATE (status, effective_end_date, predecessor_id, known_at_ts_utc)
  ON shared.underlyings TO app_worker;

GRANT SELECT, INSERT ON shared.option_contracts TO app_worker;
GRANT UPDATE (status, is_standard, known_at_ts_utc)
  ON shared.option_contracts TO app_worker;

-- Lifecycle history tables: read-only for app_worker (populated strictly by SECURITY DEFINER triggers)
GRANT SELECT ON
  shared.underlyings_lifecycle_history,
  shared.option_contracts_lifecycle_history
TO app_worker;

-- system.audit_log: INSERT-only (NO SELECT, UPDATE, DELETE) -> requires client UUID & NO RETURNING
GRANT INSERT ON system.audit_log TO app_api, app_worker, app_relay;

-- system.outbox_events: INSERT-only for app_api & app_worker; SELECT/UPDATE for app_relay
GRANT INSERT ON system.outbox_events TO app_api, app_worker;
GRANT SELECT, UPDATE ON system.outbox_events TO app_relay;

-- system.processed_events: used by idempotent consumers
GRANT SELECT, INSERT ON system.processed_events TO app_relay, app_worker;

-- Partition maintenance function callable by app_worker (owned by NOLOGIN app_schema_owner)
ALTER FUNCTION system.ensure_monthly_partitions(DATE, INT) OWNER TO app_schema_owner;
REVOKE ALL ON FUNCTION system.ensure_monthly_partitions(DATE, INT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION system.ensure_monthly_partitions(DATE, INT) TO app_worker;

-- Default privileges for future tables created by app_schema_owner
ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared
  REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared
  GRANT SELECT ON TABLES TO app_api;
ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared
  GRANT SELECT, INSERT ON TABLES TO app_worker;

-- system schema stays default-deny; every new system table requires explicit GRANTs
ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA system
  REVOKE ALL ON TABLES FROM PUBLIC;
```

## 9. Partition-Maintenance Job & Readiness Count

- **Scheduled job:** `bootstrap/partition_job_main.py` runs daily (via ACA Job in `M00e`) as `app_worker`, calling `SELECT system.ensure_monthly_partitions(:today_utc, 3)` and logging created partition names. Because it is idempotent, repeated runs are safe no-ops.
- **Readiness future-partition check:**

  ```sql
  SELECT COUNT(*)
  FROM pg_inherits i
  JOIN pg_class c ON c.oid = i.inhrelid
  JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = :schema_name
    AND i.inhparent = format('%I.%I', :schema_name, :table_name)::regclass
    AND c.relname ~ '^[a-z_]+_[0-9]{4}_[0-9]{2}$'
    AND to_date(right(c.relname, 7), 'YYYY_MM') > date_trunc('month', :ref_date::date)::date;
  ```

  - `count >= 2` is required for both `shared.chain_snapshots` and `system.audit_log` (else `GET /health/ready` returns `503`).

## 10. Outbox Relay Loop Specification

- **Poll interval:** `1.0 s` when idle; immediate re-poll when a full `batch_size` (`50`) is returned.
- **Timeouts (strictly ordered & enforced per claim transaction):**
  - `publish_timeout_seconds = 5.0` (enforced via `asyncio.wait_for(publisher.publish(event), timeout=publish_timeout_seconds)`)
  - At the **start of every claim transaction**, `OutboxRepository.claim_pending` executes millisecond-precision `SET LOCAL` timeouts. To avoid ambiguous binary-float rounding (e.g. `round()` banker's rounding or `int()` truncation), `seconds_to_ms(value)` converts deterministically via `Decimal(str(value)) * Decimal(1000)`: non-finite values (`NaN`/`Inf`), values `<= 0`, and sub-millisecond remainders (where the scaled `Decimal` is not an exact integer, e.g. `5.0001s`) are rejected with `ValidationError` / `ValueError`. For example, `5.5` → `5500ms`, `10.0` → `10000ms`.

    ```sql
    SET LOCAL lock_timeout = '10000ms';
    SET LOCAL statement_timeout = '10000ms';
    SET LOCAL idle_in_transaction_session_timeout = '15000ms';
    ```

    *(Required because PostgreSQL does not inherit `ALTER ROLE ... SET` from a `NOLOGIN` group role onto member login roles; `M00e` also sets these same defaults on `svc_relay_login`. Note: PostgreSQL `SHOW` formats exact multiples of 1000 ms as seconds, e.g. `10s`, and non-multiples as milliseconds, e.g. `5500ms`. Integration tests MUST verify effective `SHOW lock_timeout`, `SHOW statement_timeout`, and `SHOW idle_in_transaction_session_timeout` values.)*
  - **Invariant (validated strictly AFTER millisecond conversion at startup in `settings.py`):** `0 < publish_timeout_ms < lock_timeout_ms < idle_in_transaction_session_timeout_ms` AND `0 < statement_timeout_ms < idle_in_transaction_session_timeout_ms`, so a stalled downstream publisher is cancelled and retried before Postgres terminates the transaction or holds a lock too long.
- **Backoff formula** (after failure on attempt `k = attempts + 1`, where `k < max_attempts`):
  - `base_delay = 2.0` seconds, `max_delay = 300.0` seconds (5 minutes)
  - `raw_delay = min(base_delay * (2 ** (k - 1)), max_delay)` → `2s, 4s, 8s, 16s, ...`
  - `jitter = jitter_fn(0.0, min(1.0, raw_delay * 0.1))` *(injected deterministic `jitter_fn` in tests)*
  - `next_attempt_at_utc = now_utc + timedelta(seconds=raw_delay + jitter)`
- **`max_attempts`:** `5` (configurable via `OUTBOX_MAX_ATTEMPTS`). On failure when `k >= max_attempts`, set `status = 'DEAD_LETTER'`, store truncated `last_error` (max 2,000 chars, secrets redacted), and append an `OUTBOX_DEAD_LETTER` row into `system.audit_log` in the same transaction.
- **Dedupe store:** `system.processed_events (event_id, consumer_name)` — every consumer calls `INSERT INTO system.processed_events ... ON CONFLICT DO NOTHING` inside its own transaction and skips side effects when `rowcount == 0`.
- **SQLAlchemy `INSERT` without `RETURNING`:**
  ```python
  # PostgresAuditLogRepository.append & PostgresOutboxRepository.add
  stmt = insert(table).values(audit_id=entry.audit_id, ...)  # NO .returning()
  await session.execute(stmt)
  return entry.audit_id
  ```

## 10.1 `M00a-R2` Outbox Architecture: Lease-Based Two-Phase Processing vs. Per-Event Transaction (`F1/F2`)

| Dimension                   | Per-Event Short Transaction            | Lease-Based Two-Phase (`PROCESSING` + `locked_until_utc`) *(Chosen for `M00a-R2`)*                                     |
| --------------------------- | -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Schema / Migration Impact   | None                                   | Additive in `0006`: `PROCESSING` status, `locked_until_utc`, `lease_token`, `locked_by`, partial reclaim index       |
| Max Row Lock Hold           | `<= publish_timeout` (`5s`)        | **`< 10ms`** (claim tx commits *before* external `publish()`)                                                      |
| DB Pool Checkout During I/O | 1 connection held during `publish()` | **0 connections held** during external `publish()`                                                                     |
| Crash Recovery              | Immediate on TCP drop                  | Expired lease (`locked_until_utc <= now_utc`) reclaimed by any worker with a fresh `lease_token`; stale workers fenced out |
| Rollback Blast Radius       | 1 event                                | **1 event** (each finalize `UPDATE` commits in its own short UoW)                                                      |
| Delivery & Idempotency      | At-least-once + consumer dedupe        | **At-least-once** + consumer dedupe via `system.processed_events` *(never exactly-once delivery)*                    |

- **Decision:** Adopt **lease-based two-phase processing** (eliminating both `F1` batch-wide rollback and `F2` PostgreSQL row locks/pool checkout during external publishing):
  1. **Atomic claim & commit (Tx 1, ms-scale):** `claim_pending(now_utc, batch_size)` runs `SET LOCAL` timeouts, selects eligible rows (`(status = 'PENDING' AND next_attempt_at_utc <= :now_utc) OR (status = 'PROCESSING' AND locked_until_utc <= :now_utc)`) ordered by `occurred_at_utc ASC, event_id ASC` with `FOR UPDATE SKIP LOCKED LIMIT :batch_size`, generates a fresh `lease_token: UUID` (client-generated), updates each row to `status = 'PROCESSING', lease_token = :tok, locked_by = :worker_id, locked_until_utc = :now_utc + lease_duration`, and **commits Tx 1 immediately**. *(No `INSERT ... RETURNING` is used; `app_relay` holds `SELECT` on `system.outbox_events`.)*
  2. **External publish (NO DB tx / lock held):** For each claimed `(event, lease_token)`, invoke `asyncio.wait_for(publisher.publish(event), timeout=publish_timeout_seconds)`.
  3. **Per-event conditional finalize (Tx 2, ms-scale):** Open a fresh `UnitOfWork` per event and execute a fenced update:
     - *Success:* `UPDATE ... SET status='PUBLISHED', published_at_utc=:now, lease_token=NULL, locked_by=NULL, locked_until_utc=NULL WHERE event_id=:id AND status='PROCESSING' AND lease_token=:tok`.
     - *Retryable failure (`attempts + 1 < max_attempts`):* `UPDATE ... SET status='PENDING', attempts=:k, next_attempt_at_utc=:next, last_error=:err, lease_token=NULL, locked_by=NULL, locked_until_utc=NULL WHERE event_id=:id AND status='PROCESSING' AND lease_token=:tok`.
     - *Exhausted (`attempts + 1 >= max_attempts`):* `UPDATE ... SET status='DEAD_LETTER', attempts=:k, last_error=:err, lease_token=NULL, locked_by=NULL, locked_until_utc=NULL WHERE event_id=:id AND status='PROCESSING' AND lease_token=:tok`; only if `rowcount == 1`, append `OUTBOX_DEAD_LETTER` to `system.audit_log` in the same Tx 2.
     - If `rowcount == 0`, the worker lost its lease (reclaimed by another worker after expiry) and logs a sanitized warning without emitting duplicate audit entries.
  4. **Lease duration & sequential batch-starvation invariant:** `lease_duration_seconds` (default `30.0s`, locked) MUST satisfy `publish_timeout_ms < lease_duration_ms` (`5.0s < 30.0s`, validated in `Settings` and `OutboxRelayService`). Furthermore, to prevent leases from expiring merely while waiting in a sequential local processing queue (e.g. `50 × 5s = 250s > 30s`), `poll_once()` **MUST NOT** claim all `batch_size` (`50`) rows into a single lease when `batch_size * publish_timeout_ms >= lease_duration_ms`. Instead, `poll_once()` claims and processes in bounded sequential sub-batches of at most `max_claim_size = max(1, (lease_duration_ms // publish_timeout_ms) - 1)` (with `30s` lease and `5s` publish timeout, `max_claim_size = 5`, so worst-case sequential publish time is `25s < 30s`, leaving a `5s` finalize buffer) until either `batch_size` events have been processed or `claim_pending` returns `[]`. Any explicit `outbox_claim_batch_size` override MUST satisfy `outbox_claim_batch_size * publish_timeout_ms < lease_duration_ms`.
  5. **Crash, failure & idempotency semantics (Clarification 1):**
     - *Reclaim after crash & same `event_id`:* A crashed/stalled worker's `PROCESSING` row is reclaimed once `locked_until_utc <= now_utc` with a **new** `lease_token`, preserving the **exact same `event_id`** so redelivered messages remain deduplicable.
     - *Publish succeeded, DB finalize failed:* Tx 2 rolls back; the row stays `PROCESSING` until `locked_until_utc` expires (`30s`), then is reclaimed and redelivered with the same `event_id`.
     - *Stale-owner prevention:* All finalize updates require `WHERE event_id = :id AND status = 'PROCESSING' AND lease_token = :tok`; if `rowcount == 0`, the stale worker skips audit insertion and logs a sanitized warning.
     - *Atomic dead-letter & repeated audit failure:* `mark_dead_letter` and `audit_repo.append(OUTBOX_DEAD_LETTER)` run in the same Tx 2 (`append` runs only when `mark_dead_letter` returned `True`). If `audit_repo.append` fails (e.g. missing `audit_log` partition or DB outage), Tx 2 rolls back — the row does **not** become `DEAD_LETTER` without an audit record. To ensure **detection, operational visibility, and recovery** without a tight hot-loop:
       - Increment counter metric `outbox.dead_letter.audit_failures` (alert target in `M00e`: `> 0` for `>= 2` lease cycles / `> 1 min`).
       - Emit structured sanitized `ERROR` log `outbox_dead_letter_audit_failed` containing `event_id`, `attempts`, `lease_token`, `error_type`, and sanitized `error` (never payload/secrets).
       - Leave the row `PROCESSING` until `locked_until_utc` expires (`30s`), naturally bounding retries to at most 1 attempt per lease window (no CPU/DB spin loop). Once the `audit_log` partition or DB outage is repaired, the next reclaim automatically completes `DEAD_LETTER` + `OUTBOX_DEAD_LETTER` atomically.
     - *Consumer dedupe & side-effect atomicity:* DB-backed consumers **MUST** execute `INSERT INTO system.processed_events (event_id, consumer_name, processed_at_utc) ON CONFLICT DO NOTHING` inside the **same** `UnitOfWork` transaction as their state mutation (skipping mutation when `rowcount == 0`). External non-transactional side effects must use downstream idempotency keys.

## 10.2 `M00a-R2` Publisher, Ordering & Timeout Hardening (`F8`, `F10`)

- **Fail-closed production publisher (`F8`):** `build_container` raises `ConfigurationError` when `settings.app_env is AppEnv.PROD` and `event_publisher` is `None` or an instance of `NoopEventPublisher`. `NoopEventPublisher` remains allowed in `dev` and `staging`.
- **Ordering (`F10`):** `claim_pending` orders by `occurred_at_utc ASC, event_id ASC` (deterministic tie-breaker). *Explicit guarantee:* `SKIP LOCKED` lease-based delivery is **at-least-once** and does **not** guarantee strict per-aggregate FIFO across concurrent workers, retries, or lease-expiry reclaims. Consumers enforce idempotency via `system.processed_events (event_id, consumer_name)` inside their own DB transaction.
- **Timeout ownership & clock invariants (`F10`):** `PostgresOutboxRepository.__init__` validates `0 < lock_timeout_ms < idle_in_transaction_session_timeout_ms` and `0 < statement_timeout_ms < idle_in_transaction_session_timeout_ms` directly (preventing drift on direct instantiation). `OutboxRelayService` samples `clock.now_utc()` per event after `publish()` completes.

## 10.3 `M00a-R2` Additive Migration `0006_r2_integrity_and_hardening.py` & PIT Ports (`F1`–`F7`, `F9`)

*(Migrations `0001`–`0005` are **never** modified. All DB changes land in `0006`, executed as `app_schema_owner`.)*

- **`F1/F2` (Outbox lease columns & invariant):** On `system.outbox_events`, add `lease_token UUID NULL`, `locked_by TEXT NULL`, `locked_until_utc TIMESTAMPTZ NULL`; replace `status` `CHECK` to `('PENDING', 'PROCESSING', 'PUBLISHED', 'DEAD_LETTER')`; add `CHECK ((status = 'PROCESSING' AND lease_token IS NOT NULL AND locked_until_utc IS NOT NULL) OR (status <> 'PROCESSING' AND lease_token IS NULL AND locked_until_utc IS NULL))`; add partial index `idx_outbox_processing_lease ON system.outbox_events (locked_until_utc) WHERE status = 'PROCESSING'`.
- **`F6` (Relay column-level `UPDATE`):** `REVOKE UPDATE ON system.outbox_events FROM app_relay; GRANT UPDATE (status, attempts, next_attempt_at_utc, published_at_utc, last_error, lease_token, locked_by, locked_until_utc) ON system.outbox_events TO app_relay;` (payload/headers/tenant/identity columns are strictly immutable to `app_relay`).
- **`F7` (Default-privilege hardening):** `ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared REVOKE INSERT ON TABLES FROM app_worker;` so future `shared.*` tables (e.g. new history tables) require explicit `GRANT INSERT` in their creating migration.
- **`F9` (`SECURITY DEFINER` bounds):** Replace `system.ensure_monthly_partitions(ref_date DATE, months_ahead INT DEFAULT 3)` to reject `NULL`, `months_ahead < 0 OR months_ahead > 36`, and `ref_date < DATE '1990-01-01' OR ref_date > DATE '2100-12-31'` with `ERRCODE = '22023'`. Also `REVOKE ALL ON FUNCTION shared.trg_underlyings_lifecycle()` and `shared.trg_option_contracts_lifecycle()` from `PUBLIC`.
- **`F3` (Historical partition-range helper):** Add `system.ensure_partition_range(start_date DATE, end_date DATE) RETURNS TEXT[]` (`SECURITY DEFINER`, `SET search_path = pg_catalog, system, shared`, owned by `app_schema_owner`, `GRANT EXECUTE` to `app_worker` only). Rejects `NULL`, `start_date > end_date`, out-of-range dates (`1990-01-01..2100-12-31`), or span `> 36` months with `ERRCODE = '22023'`. Default partitions remain intentionally omitted so misdated rows fail fast. Expose `ensure_partition_range` on `PartitionMaintainer` and `PostgresPartitionMaintainer`.
- **`F4` (Lifecycle PIT & UTC/cutoff validation — Clarification 3):** Add `CHECK (effective_end_date IS NULL OR effective_end_date >= effective_start_date)` on `shared.underlyings` and indexes `idx_underlyings_hist_lookup ON shared.underlyings_lifecycle_history (underlying_id, new_known_at_ts_utc ASC)` and `idx_option_contracts_hist_lookup ON shared.option_contracts_lifecycle_history (contract_id, new_known_at_ts_utc ASC)`. Add `get_underlying_as_of(underlying_id, cutoff)` and `get_contract_as_of(contract_id, cutoff)` to `MarketDataRepository` / `PostgresMarketDataRepository` using the exact algorithm:
  1. Validate `cutoff.tzinfo is not None and cutoff.utcoffset() is not None` (raise `ValueError` on naive `datetime`); compute `cutoff_utc = cutoff.astimezone(UTC)`.
  2. Load base row `B`; if missing, return `None`.
  3. Load the earliest history row `H` with `new_known_at_ts_utc > cutoff_utc` ordered by `new_known_at_ts_utc ASC LIMIT 1`.
  4. If `H` exists *(before first update or between updates)*: if `H.old_known_at_ts_utc > cutoff_utc`, return `None` *(strictly before initial `known_at_ts_utc`)*; otherwise return `B` overlaid with `H`'s `old_*` lifecycle fields (`Underlying`: `old_status`, `old_effective_end`, `old_predecessor_id`, `old_known_at_ts_utc`; `OptionContract`: `old_status`, `old_is_standard`, `old_known_at_ts_utc`).
  5. If no `H` exists *(no updates ever, or on/after latest update)*: if `B.known_at_ts_utc > cutoff_utc`, return `None`; otherwise return `B`.
     All `get_*_as_of` methods normalize returned `TIMESTAMPTZ` values with `.astimezone(UTC)` and validate `start_date <= end_date`.
- **`F5` (Corporate action stable identity & cancellation — Clarification 2):** On `shared.corporate_actions`, add `corporate_action_key TEXT NOT NULL CHECK (btrim(corporate_action_key) <> '')`, `status TEXT NOT NULL DEFAULT 'announced' CHECK (status IN ('announced', 'confirmed', 'cancelled'))`, `CHECK (action_type IN (...))`, `CHECK (ratio_numerator IS NULL OR ratio_numerator > 0)`, and `CHECK (ratio_denominator IS NULL OR ratio_denominator > 0)`; replace `UNIQUE (underlying_id, action_type, effective_date, known_at_ts_utc)` with `UNIQUE (underlying_id, corporate_action_key, known_at_ts_utc)`.
  - *Identity rule:* **Never** use `action_id` (the per-revision UUID) as `corporate_action_key` for new revisions. Prefer vendor-provided identity (`vendor:<vendor_name>:<vendor_event_id>`); when absent, mint a deterministic canonical fallback (`canonical:<action_type>:<initial_effective_date>` plus optional disambiguator if multiple actions share type & date) on first ingest and reuse it unchanged across all subsequent revisions.
  - *Revision ordering, date moves & cancellation:* Order revisions by `known_at_ts_utc DESC` per `(underlying_id, corporate_action_key)`. Run `DISTINCT ON (underlying_id, corporate_action_key)` on `known_at_ts_utc <= cutoff` **before** filtering `effective_date` so postponed actions supersede stale dates. Cancellations append a revision with `status = 'cancelled'` (never `DELETE`).
  - *Legacy backfill & collisions:* `0006` backfills any pre-existing rows via `format('legacy:%s:%s:%s', underlying_id, action_type, to_char(effective_date, 'YYYY-MM-DD'))` (not `action_id::text`). Identical `(underlying_id, corporate_action_key, known_at_ts_utc)` collisions raise `SQLSTATE 23505`; blank keys raise `ValueError` / `23514`.

## 10.4 Compatibility, Rollback & Unresolved Architectural Decisions (`M00a-R2`)

- **Public HTTP API compatibility:** **100% preserved** (`contracts/openapi-v1.yaml` unchanged).
- **Internal port compatibility:**
  - `OutboxRepository.mark_published` / `mark_retry` / `mark_dead_letter` gain `lease_token: UUID` (and return `bool` indicating `rowcount == 1`); `claim_pending` gains `worker_id: str` / `lease_duration: timedelta` (returning leased `OutboxEvent` / `ClaimedOutboxEvent`). Callers are limited to `OutboxRelayService` and `M00a` tests.
  - `CorporateAction` gains `corporate_action_key: str` and `status: CorporateActionStatus`. Callers are limited to `M00a` fixtures/tests (zero production data).
  - `PartitionMaintainer` and `MarketDataRepository` changes are strictly additive.
- **Migration `0006` upgrade & rollback safety (Clarification 4):**
  - *Upgrade from `0005`:* Executes as `app_schema_owner` inside a single transactional DDL block (`down_revision = '0005'`). Backfills `corporate_action_key` using `format('legacy:%s:%s:%s', underlying_id, action_type, to_char(effective_date, 'YYYY-MM-DD'))`, verifies `0` `NULL`/blank keys and `0` duplicate `(underlying_id, corporate_action_key, known_at_ts_utc)` tuples before applying `NOT NULL` and `UNIQUE`.
  - *Safe relay shutdown requirement:* Before running `alembic downgrade 0005`, operators **MUST** stop all `options-copilot-outbox-relay` instances and allow in-flight `publish()` calls to finish.
  - *Explicit downgrade failure guards (no silent data loss):* `downgrade()` **aborts with an explicit exception** if:
    1. Any active outbox lease exists (`status = 'PROCESSING' AND locked_until_utc > now()`). Expired `PROCESSING` rows (`locked_until_utc <= now()`) are safely reset to `PENDING` with `NULL` lease columns.
    2. Restoring `UNIQUE (underlying_id, action_type, effective_date, known_at_ts_utc)` would fail due to duplicates, **or** any `corporate_action_key` has revisions with differing `effective_date` values or `status <> 'announced'` (preventing silent loss of corporate-action revision/cancellation history).
  - *Downgrade DDL (when guards pass):* Restores `status CHECK`, drops lease columns & `idx_outbox_processing_lease`, restores table-level `UPDATE` on `system.outbox_events` for `app_relay` and default `INSERT` on `shared` for `app_worker`, drops `system.ensure_partition_range`, restores prior `system.ensure_monthly_partitions`, drops `chk_underlyings_effective_dates` & lifecycle history lookup indexes, and restores `shared.corporate_actions` unique key and drops `corporate_action_key`/`status`.
- **Confirmed architectural parameters (approved in Phase 1 review):**
  1. `lease_duration_seconds = 30.0`, `publish_timeout_seconds = 5.0`.
  2. Max partition horizon = `36` months (`ensure_monthly_partitions` & `ensure_partition_range`); date bounds = `1990-01-01` to `2100-12-31`.
  3. Strict `NoopEventPublisher` rejection in `APP_ENV=prod` (no env bypass flag).

## 10.5 `R2-REV` Targeted Review Amendments (`R2-REV-01`–`R2-REV-03`, `v0.3.7`)

*(No migration `0007` is required; existing migrations `0001`–`0006` and all column-level grants remain untouched.)*

1. **Single Lease Clock Authority & Expired-Lease Finalization (`R2-REV-01`, `AC-027`):**
   - To eliminate DB/application wall-clock skew across relay instances, **PostgreSQL `clock_timestamp()`** is the sole authority for `locked_until_utc`:
     - In `claim_pending`, expired-lease reclaim checks `(status = 'PROCESSING' AND locked_until_utc <= clock_timestamp())` (while `PENDING` retry backoff `next_attempt_at_utc <= :now_utc` remains on injected `Clock` so backoff tests stay deterministic without `time.sleep`), and sets `locked_until_utc = clock_timestamp() + make_interval(secs => :lease_secs)` (reading back the DB-assigned timestamp via `SELECT` — never `INSERT ... RETURNING`).
     - In `mark_published`, `mark_retry`, and `mark_dead_letter`, the conditional fence predicate becomes:
       `WHERE event_id = :id AND status = 'PROCESSING' AND lease_token = :tok AND locked_until_utc > clock_timestamp()`.
     - Exact expiry (`locked_until_utc = clock_timestamp()`) fails (`rowcount == 0`, returns `False`), even when no other worker has reclaimed the row. `PUBLISHED` and `DEAD_LETTER` rows never match `status = 'PROCESSING'` and cannot revert to `PENDING`.
     - `OutboxRepository` method signatures remain unchanged (no extra `now_utc` parameter on `mark_*`).
2. **Pre-Publish Remaining Lease Budget & Safety Margin (`R2-REV-02`, `AC-027`):**
   - Add `outbox_lease_safety_margin_seconds: float = 2.0` to `Settings` (validated `>= 0` in exact ms, and `publish_timeout_ms + outbox_lease_safety_margin_ms < lease_duration_ms`; keeps `lease_duration_seconds = 30.0` and `publish_timeout_seconds = 5.0`).
   - Lease expiry is determined exclusively by PostgreSQL `clock_timestamp()`; that database clock is never used to measure elapsed local processing time.
   - Inject a monotonic elapsed-time source `monotonic_fn: Callable[[], float] = time.monotonic` into `OutboxRelayService` and use it only to measure time consumed by the claim/publish operation since the claim operation started (never use wall-clock subtraction or the application/database wall-clock for the local processing-time budget). Inject a deterministic fake in tests and use zero `time.sleep`.
   - Right **before** entering the `claim_pending` UoW, capture `claim_started_mono = self._monotonic_fn()` (this includes the claim transaction RTT and subsequent local queue/publish elapsed time, and is immune to DB/app wall-clock offset and NTP clock jumps).
   - Before publishing each claimed event in the sub-batch, compute `elapsed_ms = max(0, int((self._monotonic_fn() - claim_started_mono) * 1000))` and `remaining_budget_ms = lease_duration_ms - elapsed_ms`. Require **`remaining_budget_ms > publish_timeout_ms + safety_margin_ms`** (strict inequality); if `remaining_budget_ms <= publish_timeout_ms + safety_margin_ms`, skip `publish()` (do **not** mark `PUBLISHED`), increment `outbox.publish.skipped_lease_budget` (via `on_metric`), log sanitized warning `outbox_publish_skipped_insufficient_lease` (`event_id`, `remaining_budget_ms`, `required_ms`), and leave the row `PROCESSING` to expire and be reclaimed.
3. **Snapshot Observation-Time vs. Knowledge-Time Consistency (`R2-REV-03`, `AC-028`):**
   - Clarify `ChainSnapshot` bitemporal semantics: `as_of_ts_utc` = market observation timestamp; `known_at_ts_utc` = ingestion/knowledge timestamp.
   - Enforce `if self.as_of_ts_utc > self.known_at_ts_utc: raise ValueError(...)` in `ChainSnapshot.__post_init__` (preserving `as_of == known_at`, delayed feeds `as_of < known_at`, and later corrections).
   - In `PostgresMarketDataRepository.get_chain_snapshots_as_of`, require **both** `t.c.as_of_ts_utc <= cutoff_utc` AND `t.c.known_at_ts_utc <= cutoff_utc` in the `WHERE` clause (defense-in-depth against direct-SQL/legacy inconsistent rows).

## 11. Security

- **Least-privilege DB roles:** `app_api`, `app_worker`, `app_relay` are `NOLOGIN INHERIT NOBYPASSRLS` group roles (no hardcoded passwords); `M00e` login identities join them as members and connect directly (no `SET ROLE`). `SECURITY DEFINER` triggers/functions are owned by `NOLOGIN` `app_schema_owner` and pin `SET search_path = pg_catalog, shared` (or `pg_catalog, system, shared`) with `pg_catalog` first to prevent search-path shadowing.
- **No `RETURNING` / no `SELECT` on audit & outbox:** Even a SQL injection or bug in `app_api` cannot read other tenants' audit logs or outbox payloads.
- **Anti-enumeration on markets:** `GET /api/v1/markets/{code}` returns an identical `404` JSON payload (`{"code": "MARKET_NOT_FOUND", "message": "Market not found."}`) for unknown, disabled (`enabled: false`), and non-live (`go_live: false` in `prod`) markets.
- **Health endpoints:** Unauthenticated; emit only boolean check statuses (no stack traces, connection strings, or hostnames).
- **Secrets (`CR-SEC-002`):** Loaded exclusively from environment variables injected at runtime (Azure Key Vault in `M00e`).
- **Tenancy (`CR-TENANT-001`):** `M00a` owns `shared.*` and `system.*` only; `tenant.*` and RLS are wired in `M00b`.

## 12. Observability (OpenTelemetry)

- **SDK setup (`adapters/observability/otel.py`) & runtime policy (`M00a-R`):**
  - `Resource.create({"service.name": settings.service_name, "service.version": settings.app_version, "deployment.environment": settings.app_env})` — distinct default `service_name` per runtime entrypoint: `options-copilot-api` (API), `options-copilot-outbox-relay` (relay), `options-copilot-partition-job` (partition job), overridable via `SERVICE_NAME`.
  - `TracerProvider` + `BatchSpanProcessor` + `OTLPSpanExporter` (**only attached when `OTLP_ENDPOINT` is explicitly set**; disabled / `InMemorySpanExporter` via `SimpleSpanProcessor` in tests — zero network OTLP calls when unset).
  - `MeterProvider` + `PeriodicExportingMetricReader` + `OTLPMetricExporter` (**only attached when `OTLP_ENDPOINT` is explicitly set**; `InMemoryMetricReader` in tests).
  - **Global providers, ownership & auto-instrumentation lifecycle:**
    - *Global providers once per process:* Standalone runtime entrypoints (`main()`) opt into registering the global `TracerProvider` and `MeterProvider` **once per process** (guarded by a module-level lock/flag so repeated calls never warn or overwrite). `build_container` defaults to `set_global_otel=False`, giving each container/test isolated providers.
    - *No duplicate instrumentation & safe repeated lifespans:* `FastAPIInstrumentor` is attached once per `app` instance in `create_app` **before** lifespan starts (never inside lifespan). `SQLAlchemyInstrumentor` instruments `engine.sync_engine` (required for `AsyncEngine`), tracked per engine so duplicate listeners are never attached. `RedisInstrumentor` is guarded/ref-counted so repeated builds and test lifespans in the same process never emit duplicate spans or fail on teardown.
    - *Explicit provider ownership and cleanup:* `Container` owns the `TracerProvider`, `MeterProvider`, and instrumentation handles it created and explicitly uninstruments (where it owns the registration) and calls `shutdown()` on each provider during best-effort `Container.shutdown()` (and on partial `build_container()` failure).
    - *Zero OTLP network calls without `OTLP_ENDPOINT`:* `OTLPSpanExporter` and `OTLPMetricExporter` are lazily imported and attached **only** when `OTLP_ENDPOINT` is non-empty and no test `span_exporter`/`metric_reader` is supplied.
  - **Metrics emission (preserving contract #8):** `bootstrap/container.py` injects optional lightweight recording callbacks/hooks into `OutboxRelayService`, `PartitionMaintenanceUseCase`, and API HTTP middleware so `application/` and `api/` never import `adapters/`.
  - **Readiness diagnostics (`B-03`) & cleanup (`OP-01`):** `ReadinessCheckUseCase` accepts an optional framework-independent `on_check_error(dependency: str, exc: Exception)` callback wired in `bootstrap/container.py` to emit sanitized `structlog` warnings (HTTP `503` remains booleans-only). `Container.shutdown()` performs best-effort cleanup across engine, Redis, instrumentation, and OTel providers (logging sanitized errors without aborting remaining closes); partial `build_container()` failures unwind already-created resources.
  - **Canonical `market_code` format (`B-04`):** `core/canonical/models.py` validates `market_code` against `^[a-z]{2,4}$` (matching `market-profile.schema.json`, `contracts/openapi-v1.yaml`, and `api/routes_markets.py`; DB columns are unbounded `TEXT`).
  - Structured JSON logging via `structlog` injecting `trace_id`, `span_id`, `correlation_id`, `service`, and `env`, with a redaction processor stripping `authorization`, `password`, `api_key`, `token`, and `secret` keys.
- **Key Metrics:**
  - `http.server.duration` (histogram, per route & status)
  - `outbox.events.claimed` / `published` / `retried` / `dead_lettered` (counters)
  - `outbox.dead_letter.audit_failures` (counter: atomic `OUTBOX_DEAD_LETTER` audit insert failures)
- `outbox.publish.skipped_lease_budget` (counter: claimed events skipped before `publish()` due to insufficient remaining lease budget)
  - `outbox.lag_seconds` (gauge/histogram: `now - occurred_at_utc` on publish)
  - `partitions.future_months` (gauge per table: `chain_snapshots`, `audit_log`)
- **Alerts (configured in `M00e`):** `/health/ready` `503` > 1 min; `outbox.lag_seconds` p95 > 60 s; `outbox.events.dead_lettered > 0`; `partitions.future_months < 2`.

## 13. Testing Strategy (AC → Test File Mapping)

| AC         | Type                   | Test File (`backend/tests/...`)                                                                       | What It Verifies                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| ---------- | ---------------------- | ------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `AC-001` | Architecture           | `architecture/test_import_boundaries.py` + `lint-imports`                                           | All 8 `import-linter` contracts + AST contract #9 pass on empty skeleton; `india` pkg has `market_code="in"`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `AC-002` | Architecture (neg)     | `architecture/test_import_boundaries.py`                                                              | Temporary violating import (`api -> adapters`, `core -> fastapi`, market-code literal) fails with non-zero exit code.                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `AC-003` | Architecture           | `architecture/test_synthetic_market_xx.py`                                                            | Contract #10: loads synthetic `xx.yaml` + in-memory adapter via `bootstrap/` with zero core edits.                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `AC-004` | Unit                   | `unit/test_market_profile_loader.py`                                                                  | Loads `us.yaml` (`enabled=true, go_live=false`) in `dev` into typed `MarketProfile`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `AC-005` | Unit (neg)             | `unit/test_market_profile_loader.py`                                                                  | Fails startup on `market_code != filename`, `enabled=false + go_live=true`, `TODO-legal` with `go_live=true`, unapproved `legal_review_status`.                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `AC-006` | Integration            | `integration/test_markets_api.py`                                                                     | `GET /api/v1/markets` filtering and **identical `404`** for unknown, disabled, and non-live (`prod`) markets.                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `AC-007` | Unit                   | `unit/test_market_adapters.py`                                                                        | `UsMarketDataAdapter` fixture maps to canonical models (no vendor keys); `CaMarketDataAdapter` & `IndiaMarketDataAdapter` raise `NotImplementedError`.                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `AC-008` | Integration            | `integration/test_chain_snapshots_pit.py`, `integration/test_corporate_events_and_dividends_pit.py` | `DISTINCT ON` `as_of` read across 2 revisions with `cutoff` before rev1, between rev1/rev2, and after rev2; **earnings date moved after and before `cutoff`** (and `cancelled` status) on `corporate_events` and `dividends` revisions.                                                                                                                                                                                                                                                                                                                          |
| `AC-009` | Integration            | `integration/test_pit_immutability_and_lifecycle.py`                                                  | `UPDATE`/`DELETE` denied (`42501`) on **all 5 PIT tables**; duplicate `(natural_key, known_at_ts_utc)` rejected (`23505`); lifecycle-only `UPDATE` succeeds on `underlyings`/`option_contracts` + writes `*_lifecycle_history`; immutable column or non-increasing `known_at_ts_utc` rejected; **`app_worker` (and `app_api`) cannot `INSERT`/`UPDATE`/`DELETE` into `*_lifecycle_history` directly (`42501`)**.                                                                                                                       |
| `AC-010` | Integration            | `integration/test_outbox_atomicity.py`                                                                | Commit persists domain + outbox row; rollback removes both (async UoW).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `AC-011` | Integration            | `integration/test_outbox_relay.py`                                                                    | Concurrent `SKIP LOCKED` (no double-claim), exponential backoff, `DEAD_LETTER` + audit row at `max_attempts`, `publish_timeout < lock_timeout` validation & timeout retry, **as a member login inside a claim tx asserts `SHOW lock_timeout == '10s'`** (plus `statement_timeout` & `idle_in_transaction_session_timeout`), and **crash-between-publish-and-mark** redelivery deduplicated by `system.processed_events`.                                                                                                                                 |
| `AC-012` | Integration            | `integration/test_insert_only_grants.py`, `integration/test_member_login_grants.py`                 | Connects **directly as member `LOGIN INHERIT` roles** (NOT via `SET ROLE`) for `app_api`, `app_worker`, and `app_relay`; verifies `audit_repo.append` and `outbox_repo.add` succeed **without `SELECT` / `RETURNING`**, and `SELECT`/`UPDATE`/`DELETE` raise `42501`. Also verifies **every table, sequence, and function in `shared` and `system` is owned by `app_schema_owner`**, and that a table created in a subsequent migration (under `SET ROLE app_schema_owner`) automatically inherits `ALTER DEFAULT PRIVILEGES`. |
| `AC-013` | Integration + Unit     | `integration/test_redis_cache.py`, `unit/test_rate_limiter_clock.py`                                | Real Redis **`PTTL`** in `(0, 30_000]` ms (**no `time.sleep`**); injected `Clock` tests TTL/window rollover; `allow()` enforces limit.                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `AC-014` | Contract + Integration | `contract/test_openapi_v1.py`, `integration/test_health_api.py`                                     | OpenAPI v1 validation for `/health/live`, `/health/ready`, `/api/v1/markets`, `/api/v1/markets/{code}`; `ready` returns `503` on DB down, Redis down, `<2` future partitions, or 0 live markets in `prod`.                                                                                                                                                                                                                                                                                                                                                           |
| `AC-015` | Integration            | `integration/test_partition_maintenance.py`                                                           | `ensure_monthly_partitions` creates current + 3 months ahead (idempotent); month-boundary inserts (`2026-01-31T23:59:59Z` vs `2026-02-01T00:00:00Z`) route to `2026_01` and `2026_02` partitions.                                                                                                                                                                                                                                                                                                                                                                          |
| `AC-016` | CI Workflow            | `.github/workflows/backend-ci.yml`                                                                    | Runs `lint-imports`, `ruff` (check + format check), `mypy` (`--strict` on `core/`), and `pytest` with `testcontainers` on pushes/PRs touching `backend/` or `contracts/`.                                                                                                                                                                                                                                                                                                                                                                                          |

## 14. Dependencies Added (`CR-DEP-001`)

| Dependency                                                                                                                                                                                               | Version                 | Purpose                                              | License                | Risk / Justification                                                                   |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------- | ---------------------------------------------------- | ---------------------- | -------------------------------------------------------------------------------------- |
| `fastapi`                                                                                                                                                                                              | `>=0.115,<1.0`        | HTTP API & OpenAPI v1                                | MIT                    | Core stack (`ADR-002`)                                                               |
| `uvicorn[standard]`                                                                                                                                                                                    | `>=0.32,<1.0`         | ASGI server                                          | BSD-3-Clause           | Standard FastAPI runtime                                                               |
| `pydantic` / `pydantic-settings`                                                                                                                                                                     | `>=2.9,<3.0`          | DTOs & typed settings                                | MIT                    | Core stack (`ADR-002`)                                                               |
| `sqlalchemy[asyncio]`                                                                                                                                                                                  | `>=2.0.35,<3.0`       | Async persistence & Core SQL                         | MIT                    | Core stack (`ADR-002`)                                                               |
| `asyncpg`                                                                                                                                                                                              | `>=0.30,<1.0`         | Async PostgreSQL 16 driver (end-to-end)              | Apache-2.0             | Standard high-perf asyncpg driver (also used by async Alembic `env.py`)              |
| `alembic`                                                                                                                                                                                              | `>=1.14,<2.0`         | Schema migrations                                    | MIT                    | Standard SQLAlchemy migrations                                                         |
| `redis`                                                                                                                                                                                                | `>=5.2,<6.0`          | Redis cache & rate limiter                           | MIT                    | Core stack (`ADR-002`)                                                               |
| `pyyaml`                                                                                                                                                                                               | `>=6.0,<7.0`          | Market profile YAML parsing                          | MIT                    | Config loader                                                                          |
| `jsonschema`                                                                                                                                                                                           | `>=4.23,<5.0`         | Draft 2020-12 schema validation                      | MIT                    | Config loader                                                                          |
| `tzdata`                                                                                                                                                                                               | `>=2024.1`            | IANA timezone database for `zoneinfo.ZoneInfo`     | Apache-2.0             | Unconditional (all platforms): Windows dev + slim/distroless containers lack IANA tzdb |
| `opentelemetry-api` / `sdk` / `exporter-otlp`                                                                                                                                                      | `>=1.28,<2.0`         | Traces, metrics, OTLP export                         | Apache-2.0             | `ADR-002` / `standard-observability.md`                                            |
| `opentelemetry-instrumentation-fastapi` / `sqlalchemy` / `redis`                                                                                                                                   | `>=0.49b0,<1.0`       | Auto-instrumentation (matches OTel API 1.28+ line)   | Apache-2.0             | `ADR-002` / `standard-observability.md`                                            |
| `structlog`                                                                                                                                                                                            | `>=24.4,<26.0`        | Structured JSON logging + redaction                  | MIT / Apache-2.0       | `standard-observability.md`                                                          |
| *(dev)* `pytest`, `pytest-asyncio`, `pytest-cov`, `httpx`, `testcontainers[postgres,redis]`, `schemathesis`, `ruff`, `mypy`, `import-linter`, `types-PyYAML`, `types-jsonschema` | latest compatible minor | Async testing, linting, typing, boundary enforcement | MIT / Apache-2.0 / BSD | `ADR-002` overrides                                                                  |

## 15. ADR Links

- [ADR-001: Market-Agnostic Core with Configurable Market Adapters](../../adr/ADR-001-market-agnostic-core.md) (`Accepted`)
- [ADR-002: Production Stack, American Pricing Library, and Core Standard Overrides](../../adr/ADR-002-stack-pricing-and-standard-overrides.md) (`Accepted`)
- [ADR-003: US Market Data Integration Pattern (First Release)](../../adr/ADR-003-us-market-data-vendor.md) (`Accepted`)
- [ADR-005: Production-Grade from Day One](../../adr/ADR-005-production-grade-from-day-one.md) (`Accepted`)
- [ADR-008: US Vendor Contract Selection](../../adr/ADR-008-us-vendor-contract.md) (`Proposed`)

## 16. Traceability (`REQ → Design`)

| Requirement                           | Acceptance Criteria                | Design Section(s)                                                                                            |
| ------------------------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `REQ-001`, `REQ-002`, `REQ-003` | `AC-001`, `AC-002`, `AC-003` | §3 (package structure), §13 (architecture tests)                                                           |
| `REQ-004`, `REQ-005`, `REQ-006` | `AC-004`, `AC-005`, `AC-006` | §6 (loader & gate flowchart), §7 (`/api/v1/markets/{code}` `404`)                                      |
| `REQ-007`, `REQ-008`, `REQ-009` | `AC-007`                         | §3 (`core/canonical/`, `adapters/markets/`), §4 (`MarketDataAdapter` port)                           |
| `REQ-010`, `REQ-011`, `REQ-012` | `AC-008`, `AC-009`             | §5.1 (`as_of` sequence), §8 (`0002`, `0004` triggers/history, `0005` grants)                       |
| `REQ-013`, `REQ-014`              | `AC-010`, `AC-011`, `AC-012` | §5.2 (relay sequence), §8 (`0003`, `0005`), §10 (backoff, `max_attempts`, dedupe, no `RETURNING`) |
| `REQ-015`, `REQ-018`              | `AC-012`                         | §8 (`0001`, `0003`, `0005`), §10 (no `RETURNING`), §11                                            |
| `REQ-016`                           | `AC-013`                         | §4 (`CachePort`, `RateLimiterPort`, `Clock`), §13 (`PTTL` + `Clock`)                             |
| `REQ-017`                           | `AC-014`                         | §6 (readiness checks), §7 (OpenAPI v1), §12 (OTel)                                                        |
| `REQ-019`                           | `AC-014`, `AC-015`             | §8 (`0004` `ensure_monthly_partitions`), §9 (partition job & readiness count)                          |

## Change Log

| Version | Date       | Author                                      | Summary                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| ------- | ---------- | ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0.1.0   | 2026-12-17 | Antigravity (draft for Sagar Sadavarte)     | Initial `M00a-platform-core` design covering `requirements.md` v0.2.0                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| 0.2.0   | 2026-12-17 | Antigravity (draft for Sagar Sadavarte)     | `NOLOGIN INHERIT NOBYPASSRLS` roles + `M00e` login membership + member-login test; async SQLAlchemy + `asyncpg` end-to-end; all historical ports take `cutoff` & return canonical types (`UnderlyingBar`) + explicit `get_latest_chain()`; drift-free keys & statuses on `corporate_events`/`dividends` + earnings-date moved PIT tests; drop `pgcrypto`, `pg_catalog` first in `SECURITY DEFINER` `search_path`, `NOLOGIN` `app_schema_owner`, direct history `INSERT`-denied test; `ALTER DEFAULT PRIVILEGES`; relay `publish_timeout < lock_timeout` + `idle_in_transaction_session_timeout`                                                                                                                             |
| 0.3.0   | 2026-12-17 | Antigravity (draft for Sagar Sadavarte)     | Relay sets `SET LOCAL` timeouts in every claim tx (noting `ALTER ROLE` on `NOLOGIN` group role is docs-only; `M00e` sets on `svc_relay_login`) + `SHOW lock_timeout = 10s` member-login test; Alembic `env.py` runs `SET ROLE app_schema_owner` + ownership & default-privileges tests                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 0.3.1   | 2026-12-17 | Antigravity (amendment for Sagar Sadavarte) | Set `requirements_version: 0.2.1`, added `.github/workflows/backend-ci.yml` to §3 and `AC-016` to §13; set `status: In Review`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| 0.3.2   | 2026-12-17 | Antigravity (amendment for Sagar Sadavarte) | Fixed §14 OTel instrumentation version range to `>=0.49b0,<1.0` (matching OTel API `1.28+` line); added `import-linter` contract `7b` (`adapters` depends only on `core`) to §3 and `layers-and-dependency-rules.md`; set `status: In Review`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| 0.3.3   | 2026-12-17 | Antigravity (amendment for Sagar Sadavarte) | Core hardening pass: `MarketDataAdapter` historical underlying methods take `underlying_id: UUID` and added `resolve_underlying(...)` (`get_latest_chain` keeps ticker); added `append/get_*_as_of` for corporate actions and risk-free curves on `MarketDataRepository`; added `AuditCategory` and `CorporateActionType` enums to §3; deep-frozen/hashable models, UTC offset 0 & domain field validations; set `status: In Review`                                                                                                                                                                                                                                                                                                         |
| 0.3.4   | 2026-12-17 | Antigravity (amendment for Sagar Sadavarte) | Added `tzdata>=2024.1` (unconditional, Apache-2.0) to §14 for Windows + slim/distroless containers; scoped `yaml`/`jsonschema` & startup-only file I/O in `core/` exclusively to `core/config/` via contract `1b` in §3 and `layers-and-dependency-rules.md`; explicitly documented in §6 that `staging` follows `dev` visibility rules; **Approved by Sagar Sadavarte on 2026-12-17**                                                                                                                                                                                                                                                                                                                                               |
| 0.3.5   | 2026-12-17 | Antigravity (M00a-R amendment)              | Formal review amendment (`M00a-R`): set `requirements_version: 0.2.2`; added `additionalProperties: false` on `/api/v1/markets` and `422` `ErrorResponse` on `/api/v1/markets/{code}` in §7 (`V-02`, `V-03`); changed §10 `SET LOCAL` timeouts to millisecond precision with effective-ms ordering invariant incl. `statement_timeout` (`B-01`); specified §12 OTel runtime/exporter policy, `sync_engine` instrumentation, per-runtime service names, metrics hooks, readiness `on_check_error` hook, best-effort cleanup, and `^[a-z]{2,4}$` `market_code` alignment (`V-01`, `B-02`, `B-03`, `B-04`, `OP-01`); updated stale §1 reference (`D-02`); **Approved by Sagar Sadavarte on 2026-12-17**      |
| 0.3.6   | 2026-12-17 | Antigravity (M00a-R2 amendment)             | Independent review hardening (`M00a-R2`): set `requirements_version: 0.2.3`; added §10.1 (lease-based two-phase outbox design vs per-event tx comparison, `F1/F2`), §10.2 (fail-closed `prod` publisher, ordering tie-breaker, repo timeout validation, `F8/F10`), §10.3 (additive migration `0006` without touching `0001`–`0005`: lease columns/index, column-level relay `UPDATE`, `shared` default-privilege revoke, `SECURITY DEFINER` bounds, `ensure_partition_range`, lifecycle PIT `as_of` + cutoff/UTC normalization, `corporate_action_key` + `status`, `F1`–`F7`, `F9`), and §10.4 (compatibility, rollback, and unresolved decisions); **Approved by Sagar Sadavarte on 2026-12-18** (`d16c6b7`) |
| 0.3.7   | 2026-12-18 | Antigravity (R2-REV amendment)              | Final targeted review corrections (`R2-REV-01`–`R2-REV-03`): set `requirements_version: 0.2.4`; added §10.5 defining PostgreSQL `clock_timestamp()` as single lease-expiry authority (`locked_until_utc > clock_timestamp()` in `mark_*`, `<= clock_timestamp()` on reclaim), `outbox_lease_safety_margin_seconds` (`2.0s` default) plus an injected monotonic elapsed-time source for local processing elapsed time (never wall-clock subtraction) with strict `remaining_budget_ms > publish_timeout_ms + safety_margin_ms`, and `ChainSnapshot` `as_of_ts_utc <= known_at_ts_utc` + `as_of_ts_utc <= cutoff_utc` query predicate; set `status: In Review`                                                                      |
