# Checklist: Dashboard Shell

- [ ] Public routes render without sidebar/header
- [ ] Protected routes redirect to `/login` when signed out
- [ ] `resetRequired` limits navigation to reset-safe routes
- [ ] Menu built only from `MenuItem[]` config — no per-item conditionals in templates
- [ ] Non-entitled feature route: bundle NOT downloaded (check network tab)
- [ ] Admin bypass role sees all feature items
- [ ] Deep-link hard refresh on a feature route works
- [ ] Sidebar: 260 / 70 / mobile drawer + backdrop; auto-collapses <768px on route change
- [ ] Header: search `Ctrl/Cmd+K`; user menu closes on outside click + `Esc`
- [ ] Remote notification offline → fallback bell shown, no console crash
- [ ] Backend enforces same entitlements (not UI-only)
- [ ] (P) Keyboard + ARIA checks pass
- [ ] (P) Theme only via CSS variables
