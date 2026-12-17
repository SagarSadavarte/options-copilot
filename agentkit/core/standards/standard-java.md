---
id: standard-java
version: 1.0.0
applies_to: ["**/*.java"]
---
# Java Standard (Java 21)

## Rules
1. MUST target Java 21 LTS. Use `--release 21`.
2. MUST model value objects, DTOs, commands, and events as `record`s. Validate in the compact constructor.
3. MUST use `sealed` interfaces for closed hierarchies (results, domain states). Match them with exhaustive `switch` pattern matching and no `default`.
4. MUST NOT return `null` from public methods. Return `Optional<T>` for a value that may be absent, or an empty collection.
5. MUST NOT use `Optional` for fields, parameters, or collections.
6. MUST validate non-null arguments at boundaries with `Objects.requireNonNull` or the record constructor.
7. MUST be immutable by default: `final` fields, `List.copyOf`/`Map.copyOf`, no setters on domain types.
8. MUST throw unchecked domain exceptions (`extends RuntimeException`), named `<Reason>Exception`. MUST NOT swallow exceptions or catch `Exception`/`Throwable` except at top-level boundaries.
9. MUST NOT use exceptions for control flow. Return a sealed result type for expected outcomes.
10. MUST follow naming: `PascalCase` types, `camelCase` members, `UPPER_SNAKE` constants, packages all lowercase. MUST NOT use Hungarian notation or `I`-prefixed interfaces.
11. MUST package by feature, with a hexagonal layout inside each feature:
    ```
    com.acme.<service>.<feature>/
      domain/          # entities, value objects, domain services, ports (interfaces)
      application/     # use cases, orchestration, transactions
      infrastructure/  # adapters: persistence, messaging, external clients
      api/             # REST controllers, request/response DTOs
    ```
    `domain` MUST NOT depend on `application`, `infrastructure`, `api`, or frameworks.
12. MUST use `java.time` (`Instant` for timestamps). MUST NOT use `Date` or `Calendar`.
13. SHOULD keep methods ≤ 30 lines and classes ≤ 300 lines. Cyclomatic complexity ≤ 10.
14. SHOULD prefer composition over inheritance. Classes SHOULD be `final` unless designed for extension.
15. SHOULD use virtual threads for blocking I/O concurrency instead of custom thread pools.
16. MUST NOT use `var` when it hides a non-obvious type.

## Examples
```java
// GOOD
public record TenantId(UUID value) {
  public TenantId { Objects.requireNonNull(value, "value"); }
}
public sealed interface PaymentResult permits Paid, Declined {}
String msg = switch (result) {
  case Paid p -> "ok " + p.ref();
  case Declined d -> "declined " + d.reason();
};
Optional<Customer> findById(CustomerId id);

// BAD
public class TenantId { public UUID value; }      // mutable, public field
public Customer findById(Long id) { return null; } // null return
try { ... } catch (Exception e) { }                 // swallowed
```

## Tooling
- Checkstyle (Google style, adapted), SpotBugs, Error Prone + NullAway.
- ArchUnit tests enforce layer and package rules (rule 11).
- SonarQube quality gate (see `standard-sonarqube.md`).
