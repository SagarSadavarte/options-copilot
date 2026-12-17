---
id: standard-testing
version: 1.0.0
applies_to: ["**/src/test/**", "**/*.spec.ts", "**/e2e/**"]
---
# Testing Standard

## Rules
1. MUST follow TDD (red → green → refactor) for every task. No task is done without passing tests.
2. MUST follow the pyramid: many unit tests (domain/application, < 100 ms each), fewer integration tests (adapters with Testcontainers), few E2E tests (critical journeys only).
3. MUST name tests by behaviour: `should_<expected>_when_<condition>` (Java) or `it('should ... when ...')` (TS).
4. MUST structure tests as Given / When / Then (or Arrange / Act / Assert), with one behaviour per test.
5. MUST use Testcontainers for real infrastructure (PostgreSQL, Kafka, Redis). MUST NOT use in-memory substitutes like H2 for Postgres behaviour.
6. MUST cover service boundaries with consumer-driven contract tests (Pact or Spring Cloud Contract) for REST and events.
7. MUST include multi-tenancy tests proving that tenant A cannot read or modify tenant B data (API + DB/RLS).
8. MUST include security tests for authorization rules (positive and negative).
9. Coverage targets on new code: line ≥ 80%, branch ≥ 70%. Domain layer ≥ 90%. Coverage is a floor, not a goal.
10. SHOULD run mutation testing (PIT / Stryker) on domain modules, with a mutation score ≥ 60%.
11. Test data MUST be built with builders or factories (Test Data Builders / Object Mother). MUST NOT use production data. MUST use synthetic PII.
12. Tests MUST be deterministic: no `sleep`, an injected `Clock`, fixed seeds. Use Awaitility for async work.
13. MUST NOT mock types you don't own. Wrap them in an adapter and mock the port.
14. Flaky tests MUST be fixed or quarantined, with a ticket, within 2 working days.

## Examples
```java
// GOOD
@Test
void should_reject_approval_when_invoice_already_paid() {
  // given
  var invoice = anInvoice().paid().build();
  // when
  var thrown = catchThrowable(invoice::approve);
  // then
  assertThat(thrown).isInstanceOf(InvoiceAlreadyPaidException.class);
}

// BAD
@Test void test1() { Thread.sleep(2000); assertTrue(svc.doStuff() != null); }
```

## Tooling
- JUnit 5, AssertJ, Mockito, Testcontainers, Awaitility, ArchUnit, Pact.
- Jest/Karma, Playwright. JaCoCo/Istanbul coverage in the SonarQube gate. PIT/Stryker.
