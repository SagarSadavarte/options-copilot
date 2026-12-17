---
id: CS-UISHELL-001
version: 1.0
applies_to: [frontend, mfe, shell]
---
# Standard: Dashboard Shell (UI chrome, auth, entitlements)

Applies when: `agentkit/project/config/ui-shell.json` exists and `"enabled": true`.
Framework: default Angular + Module Federation. Other SPAs (React/Vue) must implement the same contracts with equivalent primitives.

## S1. Layout frame
- Root renders a global toast host + top-level router outlet.
- Public routes (`/login`, `/reset-password`, configured public pages) render OUTSIDE the shell.
- All protected routes are children of `MainLayout`, guarded by `AuthGuard`.
- `MainLayout` = full-viewport flex: Sidebar (left) + column [sticky Header 72px, scrollable content outlet].
- Below 768px: sidebar auto-collapses on resize AND on every route change; open drawer shows a dark backdrop that closes it on tap.

## S2. Sidebar
- Widths: 260px expanded, 70px icon rail (desktop collapsed), off-canvas drawer `translateX(-100%)` on mobile.
- Zones: brand header (badge + title, title hidden when collapsed) / scrollable nav / pinned footer with Sign Out (`env(safe-area-inset-bottom)` aware).
- Nav supports: flat items, group headers, dividers, accordion submenus (max-height transition).
- Active route: highlight bar + tinted background via router active state.
- MUST be driven by a typed config array — never hardcoded `*ngIf` / conditional blocks per item:
  `MenuItem { id; label; icon; route?; requiredFeature?; requiredRoles?; group?; divider?; children?: MenuItem[] }`
- Visibility = (no requiredFeature OR feature entitled OR user is platform admin) AND (no requiredRoles OR role matches).

## S3. Header (titlebar)
- Left: sidebar toggle + mobile workspace/tenant label.
- Center: global search with `Ctrl+K` / `Cmd+K` shortcut (hidden < 768px, max 720px wide).
- Right: tenant/workspace switcher, notification slot, user menu (avatar or initials, name, email, Profile, Sign Out; closes on outside click and Esc).
- Notification slot may mount a remote widget; if the remote fails to load it MUST fall back to a local bell button (never break the header).

## S4. Auth & session
- `AuthService`: stores token, decodes `role`, `tenantId`, `sub`, `username`, `resetRequired`; exposes them as observables/signals.
- Login chain: authenticate → fetch profile → load entitlements, before navigating.
- `AuthInterceptor`: adds `Authorization: Bearer <token>` (+ `X-Tenant-Id` when multi-tenant).
- `AuthGuard` (canActivate): unauthenticated → `/login`; `resetRequired` → only allow configured reset-safe routes.
- 401 from API → clear session and route to `/login`.

## S5. Entitlements
- `EntitlementsService` (TenantSettings): `{ businessMode, companyName, features: Record<string, boolean>, featureFlags }`, broadcast reactively.
- `FeatureGuard` uses **canMatch** with `data.feature` so non-entitled bundles are never downloaded.
- Platform roles in `adminBypassRoles` bypass feature checks.
- Hard-refresh safe: if entitlements are null, load them before evaluating.
- UI hiding is convenience only; the backend MUST enforce the same entitlements.

## S6. Runtime module loading (only if `moduleFederation.enabled`)
- Remote URLs come from `assets/mfe-config.json`, loaded via app initializer BEFORE routing.
- Share framework core, common, http and router as singletons.
- Each remote route: lazy `loadRemoteModule` + `FeatureGuard` + an error fallback page.

## S7. Landing dispatcher
- `/` is a `Home` dispatcher, not a page: route by role (`roleHomes`), else wait for entitlements (timeout 2s) then `defaultHome`.

## S8. Quality bars
- Keyboard: all menu items, submenus, dropdowns reachable by Tab; Esc closes overlays; visible focus.
- ARIA: `aria-expanded` on toggles/submenus, `aria-current="page"` on active link, landmark roles (nav, banner, main).
- Theme via CSS variables (`--shell-bg`, `--shell-accent`, `--shell-sidebar-w`, ...) — no hardcoded brand colors in components.
- No feature module imports shell internals; communicate through services/events only.
