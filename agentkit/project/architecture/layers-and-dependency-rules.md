---
status: In Review
locked: false
version: 0.2
---
# Layers & Dependency Rules

> Enforces Hexagonal / Ports & Adapters architecture ([ADR-001](../adr/ADR-001-market-agnostic-core.md)) inside the Python 3.12 + FastAPI modular monolith ([ADR-002](../adr/ADR-002-stack-pricing-and-standard-overrides.md), [ADR-005](../adr/ADR-005-production-grade-from-day-one.md)). All Python dependency rules are verified automatically in CI using **`import-linter`**.

## Architectural Layers & Data Flow

```mermaid
flowchart LR
  Bootstrap["bootstrap/\n(Composition Root —\nONLY package allowed to import adapters)"]
  Adapters["adapters/\n(us/ca/india MarketDataAdapter,\nAzureOpenAI LLMProvider,\nPostgres/Redis Repos,\nEntra JWKS, Pricing Libs)"]
  Canonical["core/\n(Canonical Model & Ports:\nUnderlyings, Contracts, Chains,\nEvents, Dividends, Port Protocols)"]
  Engines["engines/\n(Deterministic Engines:\nIV Rank, Liquidity Profile,\nSimilarity, Strategy, Portfolio)"]
  Agents["ai/\n(AI Gateway, Templates,\nSlot-Filler, Agents)"]
  Compliance["compliance/\n(3-Layer Guardrail:\nSlot Check, Regex,\nFail-Closed LLM Judge)"]
  App["application/\n(Use Cases & Outbox Tx)"]
  API["api/\n(FastAPI Routers, DTOs,\nAuth & X-Tenant-Id MW)"]
  UI["Angular Shell\n(Dashboard Shell Pack,\nAuthGuard, FeatureGuard)"]

  Bootstrap -.->|"wires concrete adapters into ports"| Adapters
  Bootstrap -.->|"constructs app & worker"| API
  Bootstrap -.->|"injects ports"| App
  Adapters -->|"maps vendor format -> canonical"| Canonical
  Canonical --> Engines
  Engines -->|"structured deterministic JSON"| Agents
  Agents --> Compliance
  Compliance --> App
  Engines --> App
  App --> API
  API -->|"HTTPS / JSON (OpenAPI)"| UI
```

*Dependency inversion note:* Runtime data flows from adapters into the core and out to the API, while **source-code imports** point **inward** toward `core/`. **`bootstrap/` is the sole composition root** permitted to import `adapters/` — `api/`, `application/`, `ai/`, `compliance/`, `engines/`, and `core/` all depend strictly on `core.ports` protocols.

## Proposed Backend Package Layout (`backend/src/options_copilot/`)

```text
backend/src/options_copilot/
├── bootstrap/                 # Composition root: ONLY package allowed to import adapters/ (DI wiring, entrypoints)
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
├── compliance/                # 3-layer Compliance guardrail engine (slot validator, regex, state machine, fallback)
├── ai/                        # AI gateway, versioned prompt templates, slot-filler, inbound classifier, agents
│   └── agents/                # compliance_agent, historical, market, volatility, portfolio, education
├── adapters/                  # Outbound & infrastructure implementations (imports vendor SDKs / DB / HTTP)
│   ├── markets/               # us/, ca/ (stub), india/ (stub; avoids Python keyword 'in', market_code stays "in")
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
| 1 | `Core has no outward dependencies` | `forbidden` | `options_copilot.core` **must not** import `bootstrap`, `adapters`, `api`, `application`, `ai`, `compliance`, `engines`, `fastapi`, `sqlalchemy`, `redis`, `openai`, `QuantLib`, `py_vollib`, or `legacy`. |
| 1b | `Only core.config imports yaml or jsonschema` | `forbidden` | `options_copilot.core.canonical`, `options_copilot.core.ports`, and `options_copilot.core.errors` **must not** import `yaml` or `jsonschema`. (`core/config/` is the only `core/` subpackage permitted to import `yaml`/`jsonschema` and perform startup-only file I/O.) |
| 2 | `Engines stay deterministic and pure` | `forbidden` | `options_copilot.engines` **must not** import `bootstrap`, `adapters`, `api`, `ai`, `fastapi`, `sqlalchemy`, `redis`, `openai`, `httpx`, `requests`, or `legacy`. |
| 3 | `Compliance is isolated from vendor SDKs and API` | `forbidden` | `options_copilot.compliance` **must not** import `bootstrap`, `adapters`, `api`, `fastapi`, `sqlalchemy`, `openai`, or `legacy`. |
| 4 | `AI & agents never import vendor SDKs directly` | `forbidden` | `options_copilot.ai` **must not** import `bootstrap`, `adapters`, `openai`, `azure`, `httpx`, `requests`, `fastapi`, or `legacy`. (All LLM calls go through `core.ports.LLMProvider`.) |
| 5 | `No production code imports legacy` | `forbidden` | `options_copilot` (entire package) **must not** import `legacy`. |
| 6 | `Market adapters are mutually independent` | `independence` | `adapters.markets.us`, `adapters.markets.ca`, and `adapters.markets.india` **must not** import one another. |
| 7 | `Strict layered architecture (bootstrap at top)` | `layers` | `bootstrap` → `api` → `application` → `ai` / `compliance` / `engines` → `core` (no reverse imports). `adapters` sits parallel below `bootstrap` and may only depend on `core` (ports/canonical). |
| 7b | `Adapters depend only on core` | `forbidden` | `options_copilot.adapters` **must not** import `bootstrap`, `api`, `application`, `ai`, `compliance`, or `engines`. |
| 8 | `Only bootstrap imports adapters` | `forbidden` | `api`, `application`, `ai`, `compliance`, `engines`, and `core` **must not** import `options_copilot.adapters` (including `adapters.persistence` / `sqlalchemy` directly). `options_copilot.bootstrap` is the **only** package permitted to import `options_copilot.adapters`. |
| 9 | `Shared core contains no market-code literals` | *custom pytest / AST check* | Automated architecture test asserting no `if market_code == "us"` (or `"ca"`/`"in"`) branching inside `core/`, `engines/`, `compliance/`, or `ai/`. |
| 10 | `Zero-core-edit synthetic market test` | *pytest fitness test* | Registers a synthetic market `xx` using only `xx.yaml` + an in-memory `MarketDataAdapter` stub wired via `bootstrap` and exercises pricing, compliance, and similarity end-to-end with zero edits to `core/`. |

## Frontend Boundary Rules (Angular)

Per `agentkit/core/standards/ui-dashboard-shell.md` (`CS-UISHELL-001`):
- No feature module imports shell internals; modules communicate through services and typed events only.
- All protected routes use `AuthGuard` (`canActivate`) and gated features use `FeatureGuard` (`canMatch`).
- All API calls flow through generated/typed OpenAPI clients in `frontend/` matching `contracts/`.
