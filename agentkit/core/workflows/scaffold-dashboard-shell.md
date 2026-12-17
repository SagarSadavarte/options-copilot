# Workflow: Scaffold Dashboard Shell

Trigger: project config `agentkit/project/config/ui-shell.json` enabled AND (new UI app OR `/shell` command OR spec requests dashboard UI).
Persona: `persona-frontend-engineer` / `persona-enterprise-architect` (build), `persona-code-reviewer` (check).

0. Read `agentkit/core/standards/ui-dashboard-shell.md` and `agentkit/project/config/ui-shell.json`.
1. Fill `agentkit/core/templates/ui-shell-spec.md` into `agentkit/project/specifications/ui-shell/design.md` (or `ui-shell-spec.md`) from config. Unknown values → ask, never guess endpoints.
2. STOP for human approval of the spec (hard gate).
3. Generate in this order, one commit-sized step each:
   a. Theme tokens (CSS variables) + global layout styles
   b. `AuthService`, `AuthInterceptor`, `AuthGuard`
   c. `EntitlementsService`, `FeatureGuard` (`canMatch`)
   d. `menu.config.ts` (from spec table) + `MenuService` filter
   e. `SidebarComponent`, `HeaderComponent`, `MainLayoutComponent`, `Toast`
   f. `HomeDispatcher` + routes
   g. (optional) `ConfigService` + `mfe-config.json` + federation config
4. Tests: guard logic (auth, reset, feature, bypass, hard refresh), menu filtering, responsive collapse, remote-fallback.
5. Run `agentkit/core/checklists/dashboard-shell.md`. Any fail → fix before reporting done.

- `mvp` mode: may skip 3g and the a11y polish items marked `(P)` in the checklist.
- `production` mode: nothing skipped.
