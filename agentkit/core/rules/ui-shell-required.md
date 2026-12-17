---
id: CR-UISHELL-001
severity: major
applies_to: [frontend, mfe, shell]
---
# Rule: Use the Dashboard Shell for app UI

When developing any authenticated UI in a project whose `agentkit/project/config/ui-shell.json` exists and has `"enabled": true`, you MUST build inside the shell defined by `agentkit/core/standards/ui-dashboard-shell.md`.

## MUST
- Add new UI modules by: (1) a `MenuItem` entry, (2) a route with `FeatureGuard` (`canMatch`) if gated, (3) the feature key in entitlements.
- Run `agentkit/core/workflows/scaffold-dashboard-shell.md` first if the shell does not yet exist.
- Enforce identical entitlements on the backend (UI hiding is convenience only).

## MUST NOT
- Create a second layout, sidebar, header, or auth flow inside a feature module or remote MFE.
- Import shell internals from feature modules; communicate through services/contracts/events only.

## Precedence
Project spec > this rule > generic UI standards.
Set `"enabled": false` (or omit `agentkit/project/config/ui-shell.json`) for CLI/backend-only projects — this rule and its workflow then stay dormant.
