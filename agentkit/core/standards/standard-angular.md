---
id: standard-angular
version: 1.0.0
applies_to: ["**/*.ts", "**/*.html", "**/*.scss", "angular.json"]
---
# Angular Standard (17+)

## Rules
1. MUST use standalone components, directives, and pipes. MUST NOT add new `NgModule`s.
2. MUST set `changeDetection: ChangeDetectionStrategy.OnPush` on every component.
3. MUST use signals (`signal`, `computed`, `effect`) for local and shared state. Use `input()`, `output()`, and `model()` instead of decorators.
4. MUST use the built-in control flow (`@if`, `@for` with `track`, `@switch`). `@defer` SHOULD be used for heavy, below-the-fold UI.
5. MUST follow a feature-first folder structure:
   ```
   src/app/
     core/        # singletons: auth, interceptors, config, layout
     shared/      # reusable dumb UI, pipes, utils (no feature deps)
     features/<feature>/
       data-access/  # services, stores, API clients
       ui/           # presentational components
       feature/      # routed/smart components
       <feature>.routes.ts
   ```
   `shared` MUST NOT import from `features`. Features MUST NOT import from each other's internals.
6. State: MUST keep component-local state in signals and feature state in a signal store service (or NgRx SignalStore). SHOULD NOT introduce global stores without a design decision.
7. MUST use typed reactive forms (`FormGroup<{...}>`, `nonNullable`). MUST NOT use `UntypedFormGroup`.
8. MUST handle cross-cutting HTTP concerns in functional interceptors (`HttpInterceptorFn`): auth token, correlation ID header, error mapping. Components MUST NOT call `HttpClient` directly; they use data-access services.
9. MUST enable `strict` TypeScript and strict templates. MUST NOT use `any`. Use `unknown` and narrow it.
10. MUST lazy-load feature routes (`loadComponent` / `loadChildren`).
11. MUST meet WCAG 2.2 AA: semantic HTML, labels for all inputs, keyboard navigation, visible focus, ARIA only when native semantics fall short, color contrast ≥ 4.5:1.
12. MUST NOT use `innerHTML` or `bypassSecurityTrust*` without security review.
13. MUST unsubscribe automatically (`takeUntilDestroyed`, `toSignal`, `async` pipe).
14. Testing: MUST unit-test components and services (Jest or Karma/Jasmine with TestBed / harnesses). MUST cover critical journeys with Playwright E2E. SHOULD run axe checks in E2E.

## Examples
```ts
// GOOD
@Component({
  selector: 'app-invoice-list',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `@for (i of invoices(); track i.id) { <app-invoice-row [invoice]="i" /> }`,
})
export class InvoiceListComponent {
  private store = inject(InvoiceStore);
  invoices = this.store.invoices;          // Signal<Invoice[]>
}

export const correlationInterceptor: HttpInterceptorFn = (req, next) =>
  next(req.clone({ setHeaders: { 'X-Correlation-Id': crypto.randomUUID() } }));

// BAD
@NgModule({...}) export class InvoiceModule {}
constructor(private http: HttpClient) { this.http.get<any>('/api').subscribe(r => this.data = r); }
```

## Tooling
- ESLint (`@angular-eslint`, `prefer-on-push`, `no-explicit-any`), Prettier.
- `eslint-plugin-boundaries` or Nx module boundaries for rule 5.
- axe-core / `@axe-core/playwright`, Lighthouse CI.
