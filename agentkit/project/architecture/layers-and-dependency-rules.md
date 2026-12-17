---
status: In Review
locked: false
version: 0.1
---
# Layers & Dependency Rules

> Enforces Hexagonal / Ports & Adapters architecture ([ADR-001](../adr/ADR-001-market-agnostic-core.md)) inside the Python 3.12 + FastAPI modular monolith ([ADR-002](../adr/ADR-002-stack-pricing-and-standard-overrides.md), [ADR-005](../adr/ADR-005-production-grade-from-day-one.md)). All Python dependency rules are verified automatically in CI using **`import-linter`**.

## Architectural Layers & Data Flow

```mermaid
flowchart LR
  Adapters["Adapters\n(us/ca/in MarketDataAdapter,\nAzureOpenAI LLMProvider,\nPostgres/Redis Repos,\nEntra JWKS)"]
  Canonical["Canonical Model & Ports\n(Underlyings, Contracts, Chains,\nEvents, Dividends, Port Protocols)"]
  Engines["Deterministic Engines\n(Pricing/Greeks/IV, IV Rank,\nLiquidity Profile, Similarity,\nStrategy, Portfolio)"]
  Agents["Agents & AI Gateway\n(Template Slot-Filling,\nLLMProvider Call, Historical/\nMarket/Vol/Portfolio/Edu)"]
  Compliance["3-Layer Compliance Guardrail\n(Layer 1 Templates, Layer 2 Regex,\nLayer 3 Fail-Closed LLM Judge)"]
  API["API Layer\n(FastAPI Routers, Pydantic DTOs,\nAuth & X-Tenant-Id Middleware,\nOpenAPI Contracts)"]
  UI["Angular Shell\n(Dashboard Shell Pack,\nAuthGuard, FeatureGuard,\nFeature Modules)"]

  Adapters -->|"maps vendor format -> canonical"| Canonical
  Canonical --> Engines
  Engines -->|"structured deterministic JSON"| Agents
  Agents --> Compliance
  Compliance -->|"audited, approved prose"| API
  Engines -->|"deterministic metrics"| API
  API -->|"HTTPS / JSON (OpenAPI)"| UI
```

*Dependency inversion note:* Data flows left-to-right, while **source-code imports** point **inward** toward `Canonical Model & Ports` (adapters implement ports defined inside `core.ports`; `core` never imports `adapters`).

## Proposed Backend Package Layout (`backend/src/options_copilot/`)

```text
backend/src/options_copilot/
├── core/                      # Market-agnostic, framework-agnostic domain core
│   ├── canonical/             # Canonical dataclasses / value objects (no vendor/exchange fields)
│   ├── ports/                 # Protocols: MarketDataAdapter, PricingEngine, LLMProvider, Repositories, Clock
│   ├── config/                # MarketProfile loader & validator (reads agentkit/project/config/markets/*.yaml)
│   └── pricing/               # Pricing dispatch (selects European vs American by exercise_style flag)
├── engines/                   # Pure deterministic calculation modules (no FastAPI, no vendor SDKs, no LLM)
│   ├── iv_rank/
│   ├── liquidity_profile/
│   ├── similarity/
│   ├── strategy/
│   └── portfolio/
├── compliance/                # 3-layer Compliance guardrail engine (rule evaluator, state machine, fallback)
├── ai/                        # AI gateway, versioned prompt templates, slot-filler, agent orchestrator
│   └── agents/                # compliance_agent, historical, market, volatility, portfolio, education
├── adapters/                  # Outbound & infrastructure implementations (imports vendor SDKs / DB / HTTP)
│   ├── markets/               # us/, ca/ (stub), in/ (stub)
│   ├── pricing/               # py_vollib_engine.py, quantlib_engine.py
│   ├── llm/                   # azure_openai_provider.py
│   ├── persistence/           # SQLAlchemy models, Alembic migrations, Postgres repos, outbox, audit repo
│   ├── cache/                 # Redis adapter
│   └── auth/                  # Entra External ID JWKS verifier
├── application/               # Use-case orchestration (ties ports, engines, agents, compliance, outbox tx)
└── api/                       # FastAPI app, routers (v1), request/response DTOs, middleware, error handlers
```

## Explicit `import-linter` Contracts (CI-Enforced)

Configured in `backend/pyproject.toml` under `[tool.importlinter]` and executed on every PR:

| # | Contract Name | Type | Rule |
|---|---|---|---|
| 1 | `Core has no outward dependencies` | `forbidden` | `options_copilot.core` **must not** import `adapters`, `api`, `application`, `ai`, `compliance`, `engines`, `fastapi`, `sqlalchemy`, `redis`, `openai`, `QuantLib`, `py_vollib`, or `legacy`. |
| 2 | `Engines stay deterministic and pure` | `forbidden` | `options_copilot.engines` **must not** import `adapters`, `api`, `ai`, `fastapi`, `sqlalchemy`, `redis`, `openai`, `httpx`, `requests`, or `legacy`. |
| 3 | `Compliance is isolated from vendor SDKs and API` | `forbidden` | `options_copilot.compliance` **must not** import `adapters`, `api`, `fastapi`, `sqlalchemy`, `openai`, or `legacy`. |
| 4 | `AI & agents never import vendor SDKs directly` | `forbidden` | `options_copilot.ai` **must not** import `adapters`, `openai`, `azure`, `httpx`, `requests`, `fastapi`, or `legacy`. (All LLM calls go through `core.ports.LLMProvider`.) |
| 5 | `No production code imports legacy` | `forbidden` | `options_copilot` (entire package) **must not** import `legacy`. |
| 6 | `Market adapters are mutually independent` | `independence` | `adapters.markets.us`, `adapters.markets.ca`, and `adapters.markets.in` **must not** import one another. |
| 7 | `Strict layered architecture` | `layers` | `api` → `application` → `ai` / `compliance` / `engines` → `core` (no reverse imports). |
| 8 | `API does not import persistence internals` | `forbidden` | `options_copilot.api` **must not** import `adapters.persistence` or `sqlalchemy` directly (routes call `application` use cases only). |
| 9 | `Shared core contains no market-code literals` | *custom pytest / AST check* | Automated architecture test asserting no `if market_code == "us"` (or `"ca"`/`"in"`) branching inside `core/`, `engines/`, `compliance/`, or `ai/`. |
| 10 | `Zero-core-edit synthetic market test` | *pytest fitness test* | Registers a synthetic market `xx` using only `xx.yaml` + an in-memory `MarketDataAdapter` stub and exercises pricing, compliance, and similarity end-to-end with zero edits to `core/`. |

## Frontend Boundary Rules (Angular)

Per `agentkit/core/standards/ui-dashboard-shell.md` (`CS-UISHELL-001`):
- No feature module imports shell internals; modules communicate through services and typed events only.
- All protected routes use `AuthGuard` (`canActivate`) and gated features use `FeatureGuard` (`canMatch`).
- All API calls flow through generated/typed OpenAPI clients in `frontend/` matching `contracts/`.
