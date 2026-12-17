---
status: In Review
locked: false
version: 0.1
---
# Deployment & Infrastructure Architecture

> All cloud infrastructure is provisioned via **Terraform IaC** under `infra/` (no click-ops production resources). Initial production runtime is **Azure Container Apps (ACA)** with a clean scale-later path to **Azure Kubernetes Service (AKS)**. See [ADR-002](../adr/ADR-002-stack-pricing-and-standard-overrides.md) and [ADR-005](../adr/ADR-005-production-grade-from-day-one.md).

## Azure Production Topology (Single Region — First Release)

```mermaid
flowchart TB
  subgraph Edge["Edge & Identity"]
    Users["Users (Browser)"]
    CDN["Azure Static Web Apps / Front Door\n(Angular Dashboard Shell + TLS + WAF)"]
    Entra["Microsoft Entra External ID\n(OIDC / OAuth2, custom domains)"]
  end

  subgraph VNet["Azure VNet (Private Networking)"]
    subgraph ACA["Azure Container Apps Environment\n[Scale-later: AKS]"]
      API["options-copilot-api\n(FastAPI + Gunicorn/Uvicorn)\n[Scale-later: replica count autoscaling]"]
      Worker["options-copilot-worker\n(Ingestion, QuantLib backfill,\nfeature vector builds)"]
      Relay["options-copilot-outbox-relay\n(Polls outbox_events via SKIP LOCKED)"]
    end

    subgraph Data["Managed Data Tier (Private Endpoints)"]
      PG[("Azure Database for PostgreSQL 16\nFlexible Server + pgvector\n[Scale-later: Read Replicas, TimescaleDB]")]
      Redis[("Azure Cache for Redis\n(Cache, rate limits, token budgets)")]
    end

    KV["Azure Key Vault\n(Managed Identity access only)"]
  end

  subgraph Obs["Observability"]
    OTel["OpenTelemetry Collector / Azure Monitor\n(Traces, Metrics, Structured Logs)"]
  end

  subgraph Ext["External Services (HTTPS Egress)"]
    AOAI["Azure OpenAI Service\n(Approved region, Private Endpoint optional)"]
    Vendors["US Market Data Vendors\n(TBD per ADR-008)"]
    Kafka["[Scale-later] Kafka / Event Hubs\n(Config switch from outbox relay)"]
  end

  Users -->|HTTPS| CDN
  Users -->|OIDC PKCE| Entra
  CDN -->|HTTPS /api/v1| API

  API --> PG
  API --> Redis
  API -->|Managed Identity| KV
  API --> AOAI
  API --> OTel

  Worker --> PG
  Worker --> Redis
  Worker -->|Managed Identity| KV
  Worker --> Vendors
  Worker --> OTel

  Relay --> PG
  Relay -.->|"[Scale-later]"| Kafka
  Relay --> OTel
```

## Runtime Workloads

| Container App | Responsibility | Scaling & Health |
|---|---|---|
| **`options-copilot-api`** | Serves versioned FastAPI REST endpoints (`/api/v1/*`), JWT/tenant middleware, synchronous deterministic queries, AI gateway, and 3-layer Compliance guardrail. | HTTP concurrency trigger; liveness `/health/live`, readiness `/health/ready` (checks Postgres + Redis + market profiles loaded). |
| **`options-copilot-worker`** | Runs scheduled daily/delayed chain ingestion, historical backfill (`QuantLib` bulk IV/Greeks), `pgvector` feature indexing, and walk-forward outcome labeling. | Run as ACA Job (scheduled/on-demand) or background worker container; isolated CPU/memory so backfills never starve API latency. |
| **`options-copilot-outbox-relay`** | Polls `outbox_events` (`status = 'PENDING'`, `FOR UPDATE SKIP LOCKED`), dispatches internal/external handlers, increments `attempts` with exponential backoff, moves exhausted rows to `DEAD_LETTER` with alert. | Single active instance (or multiple concurrent instances safely coordinated by `SKIP LOCKED`); later points to Kafka broker via config only. |

## Environments (`dev` / `staging` / `prod`)

All three environments are isolated Azure resource groups/subscriptions managed by parameterized Terraform modules under `infra/terraform/`:

| Dimension | `dev` | `staging` | `prod` |
|---|---|---|---|
| **Purpose** | Active development & automated PR preview/integration checks | Pre-release verification, migration dry-runs, held-out compliance evaluation, contract tests | Live external users |
| **Market data** | Recorded fixtures / sandbox vendor tier | Delayed/EOD vendor feed (once `ADR-008` accepted) | Licensed vendor feed (`ADR-008` `Accepted`) |
| **`us.yaml` `go_live`** | `false` allowed (`enabled: true`) | `false` allowed until release gate | **Must be `true`** (zero `TODO-legal` markers in `compliance_profile`) |
| **Database** | Small Flexible Server (ephemeral/resettable) | Production-like schema + subset backfill | Zone-redundant Flexible Server (`TODO-verify` SKU), automated daily backups + PITR |
| **Secrets** | Separate `dev` Key Vault | Separate `staging` Key Vault | Separate `prod` Key Vault with strict RBAC & audit logging |
| **AI / Compliance** | Full 3-layer guardrail enabled (mock/pinned dev deployment) | Full 3-layer guardrail against pinned staging deployment | Full 3-layer guardrail; pinned `model_version`; modified abuse monitoring / zero-retention verified |
| **Deploy trigger** | Merge to `main` | Tag / release candidate | Manual approval gate + passing CI (SonarQube, security scans, contract tests, `agentkit validate`, `validate_markets.py`) |

## CI/CD Pipeline (GitHub Actions)

Every PR runs:
1. `agentkit/core/scripts/validate.sh` + `agentkit/project/scripts/validate_markets.py`
2. Backend: `ruff check`, `ruff format --check`, `mypy`, `import-linter`, `pytest` (unit + `hypothesis` + known-answer pricing tests + `testcontainers` Postgres/RLS cross-tenant tests)
3. Frontend: Angular lint, unit tests, production build
4. Contract tests: OpenAPI validation (`schemathesis` / `pact-python`) + outbox event schema checks
5. Security scans: SAST, dependency vulnerability scan, container image scan, secret scan
6. **SonarQube** quality gate (`pytest-cov` Cobertura XML + Angular lcov)
7. Terraform: `terraform fmt -check`, `terraform validate`, `terraform plan` (on `infra/` changes)

## Scale-Later Items (Pure Capacity Only — [ADR-005](../adr/ADR-005-production-grade-from-day-one.md))

The following items are **explicitly marked scale-later** and require **zero architectural redesign** when activated:
- **Replica counts** (higher min/max ACA replicas & CPU-based worker pools)
- **Kubernetes / AKS** (same OCI container images + Helm/Terraform manifests)
- **Kafka broker / Azure Event Hubs** (flip outbox relay sink config + enable `standard-kafka.md`)
- **Multi-region deployment** (active-passive / active-active failover with Front Door)
- **PostgreSQL read replicas** (route heavy read-only `M01` similarity queries to replica)
- **TimescaleDB** (convert `chain_snapshots` partitioned tables to hypertables with compression)
