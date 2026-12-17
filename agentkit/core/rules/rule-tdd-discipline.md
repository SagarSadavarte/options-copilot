---
id: CR-TDD-001
title: Test-Driven Development Discipline
severity: blocker
applies_to: [all-agents, production-code]
---
# CR-TDD-001: Test-Driven Development Discipline

## Statement
Every behaviour change starts with a failing automated test that comes from an acceptance criterion. A task is not done until all tests pass.

## Rationale
Writing tests first makes the acceptance criteria executable, pushes code towards testable designs, and gives a safety net for refactoring. That safety net matters most for agent-written code.

## MUST
- Turn each `AC-xxx` in scope into at least one automated test before implementing it.
- Name tests after behaviour, e.g. `should_reject_when_tenant_mismatch`, and reference the AC ID in a comment or tag.
- Keep tests deterministic: no real clocks, random values, network calls or test-order dependencies.
- Run the full relevant suite (via the `project.yaml` commands) before marking a task done.
- Cover failure paths: validation errors, authorization failures, tenant isolation, idempotency.
- Meet the coverage threshold defined in `project.yaml`. If none is defined, ≥ 80% line coverage on changed code.

## MUST NOT
- Write production code before you have seen a failing test.
- Delete, skip (`@Disabled`, `xit`, `skip`) or weaken tests to get a green build.
- Assert on implementation details when you could assert on observable behaviour.
- Mark a task done while tests are failing or flaky.

## Examples
**Compliant**
```java
// AC-012: rejects cross-tenant read
@Test void should_deny_access_when_tenant_differs() {
  var result = service.get(otherTenantId, resourceId);
  assertThat(result).isEqualTo(AccessDenied.INSTANCE);
}
```
**Violating**
```java
@Disabled("flaky") @Test void should_deny_access_when_tenant_differs() { ... }
```

## How agents verify
- In the task log, show test output that fails first and then passes.
- Check that every in-scope AC maps to a test: grep for the AC IDs in the test sources.
- Check that the diff disables or deletes no tests unless the task says so.

## Exceptions process
Untestable glue code (for example generated clients) can be excluded only if `design.md` lists it under the testing strategy. Any test removal must be justified in the PR and approved by a human reviewer.
