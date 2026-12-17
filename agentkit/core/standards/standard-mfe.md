---
id: CS-MFE-001
version: 1.0
applies_to: ["**/shell/**", "**/mfe/**", "**/remotes/**", "**/libs/**", "**/federation.config.*", "**/webpack.config.*", "**/module-federation.*", "angular.json"]
---
# Micro-Frontend (MFE) & Shell Architecture Standard

## Rules

### Shell Responsibilities
1. The Shell application MUST own all cross-cutting platform concerns so remotes remain thin, focused, and consistent:
   - **Authentication & SSO:** token acquisition, session lifecycle, silent refresh, and unauthenticated redirects.
   - **Tenant / Workspace Context:** active tenant/workspace switcher and immutable reactive context broadcast to remotes.
   - **Global Navigation & Layout:** top bar, sidebar, breadcrumbs, route guards, and responsive chrome.
   - **Shared Design System / UI Kit:** tokens, base components, icons, and accessibility primitives.
   - **HTTP Pipeline:** functional interceptors (`HttpInterceptorFn`) for auth tokens, tenant headers, correlation IDs (`X-Correlation-Id`), and centralized error normalization.
   - **Resilience & Observability:** global error boundary (isolating failed remote loads with fallback UI), telemetry/RUM instrumentation, and feature-flag evaluation.
2. The Shell MUST NOT contain domain-specific business logic, domain state, or direct API calls belonging to any bounded context.

### Remote MFE Responsibilities
3. Each Remote MFE MUST map to a **single bounded-context UI domain** (aligned with backend bounded contexts / vertical slices).
4. Each Remote MFE MUST be **independently buildable, deployable, and routable**, exposing a single lazy-loaded entry point (route config / standalone root component) via Module Federation, Native Federation, or workspace lazy-loaded micro-app boundaries.
5. Remotes MUST lazy-load all internal routes and heavy views (`loadChildren` / `loadComponent` / `@defer`) so initial Shell bootstrap remains fast.
6. Remotes SHOULD be runnable in standalone harness mode (mocked Shell context + auth/tenant stubs) for local development and isolated CI testing.

### Strict Boundary Rules
7. **Zero Direct Cross-MFE Imports:** A Remote MFE MUST NOT import components, services, stores, models, or styles directly from another Remote MFE.
8. **Contract-Only Communication:** Cross-MFE and Shell-to-MFE communication MUST happen exclusively through:
   - **Shell Router** (URL state, query params, route transitions),
   - **Typed Event Bus / Shell Context Signals** (published via a versioned contracts library), or
   - **Versioned Shared Contracts** (`@org/contracts` — DTOs, event payloads, navigation intents).
9. **Versioned Shared Singleton Libraries:** Framework core (`@angular/core`, `@angular/router`, `rxjs`), auth/tenant context, and the design system MUST be shared as **strictly versioned singletons** (`singleton: true`, explicit semver ranges). Shared libraries MUST NOT depend on any Remote MFE.
10. **CSS & Style Isolation:** Remotes MUST use encapsulated styling (`ViewEncapsulation.Emulated` or Shadow DOM), prefixed component selectors (`<mfe-prefix>-*`), and CSS custom properties from the Shell design tokens. Remotes MUST NOT mutate global resets, `:root` tokens, or unscoped element selectors.
11. **Independent Testing:** Each Remote MFE MUST maintain its own unit, component, and contract test suites that pass without booting other remotes. Integration/E2E suites SHOULD test Shell + Remote composition via contract mocks and critical cross-MFE journeys.
12. **Graceful Degradation:** Loading a remote MUST be wrapped in an error/timeout boundary so an unavailable or failing remote renders a localized fallback without crashing the Shell or sibling MFEs.

## Examples
```ts
// GOOD — Shell lazy-loads remote route with error fallback
export const SHELL_ROUTES: Routes = [
  {
    path: 'billing',
    canMatch: [authGuard, featureFlagGuard('mfe-billing')],
    loadChildren: () =>
      loadRemoteModule('billing', './Routes')
        .then(m => m.BILLING_ROUTES)
        .catch(() => import('./fallbacks/remote-unavailable.routes').then(m => m.FALLBACK_ROUTES)),
  },
];

// GOOD — Remote reads tenant context & publishes typed event via shared contract
@Component({
  selector: 'billing-invoice-list',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `...`,
})
export class InvoiceListComponent {
  private readonly shellContext = inject(SHELL_CONTEXT_TOKEN);
  private readonly bus = inject(SHELL_EVENT_BUS);

  readonly tenantId = this.shellContext.activeTenantId; // Signal<string>

  openCustomer(customerId: string): void {
    this.bus.emit({ type: 'NAVIGATE_CUSTOMER', payload: { customerId } });
  }
}

// BAD — Direct cross-MFE import & global style mutation
import { CustomerCardComponent } from '../../../mfe-customers/src/app/customer-card.component';
// BAD — Unscoped global CSS inside a remote
// styles.scss: body { font-size: 13px !important; }
```

## Tooling
- **Module Boundaries:** `@nx/enforce-module-boundaries` (tag rules: `scope:shell`, `scope:mfe-<domain>`, `type:contracts`, `type:ui-kit`) or `eslint-plugin-boundaries` to fail CI on any cross-MFE import.
- **Style Isolation:** Stylelint with selector prefix enforcement and ban on unscoped root/global overrides in remote projects.
- **Federation & Dependency Checks:** Native Federation / Module Federation singleton version validation in CI (`strictVersion` for core runtimes and shared contracts).
- **Testing:** Independent unit/component test targets per MFE (Jest/Vitest) + Playwright Shell composition E2E and contract tests.
