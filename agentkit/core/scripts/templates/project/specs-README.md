# Module Specifications

Each module lives in its own subdirectory: `agentkit/project/specifications/<module-id>-<slug>/`.

## Required Files per Active Module
1. `requirements.md` — Problem statement, scope, functional & non-functional requirements, and **Acceptance Criteria**.
2. `design.md` — Architecture, API/event contracts, data model, **Security**, and **Traceability** back to requirements.
3. `tasks.md` — Ordered, atomic implementation tasks (TDD red -> green -> refactor).

## Lifecycle & Approval Gate

```
Draft -> In Review -> Approved -> Implementing -> Verified -> Closed
```

- Allowed front-matter `status:` values: `Not Started`, `Draft`, `In Review`, `Approved`, `Implementing`, `Verified`, `Closed`.
- Only a human may set `status: Approved`.
- **Hard gate:** `tasks.md` must not enter `Implementing` unless both `requirements.md` and `design.md` have `status: Approved`.
- Run `agentkit/core/scripts/validate.ps1` (or `agentkit/core/scripts/validate.sh`) to verify specs and gates.
