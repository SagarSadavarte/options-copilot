---
id: standard-sonarqube
version: 1.0.0
applies_to: ["**/*"]
---
# SonarQube Quality Gate Standard

All repositories MUST enforce the **Clean as You Code** methodology: every pull request and main-branch build MUST pass the SonarQube Quality Gate.

## Quality Gate Thresholds
| Metric | New Code (Blocking) | Overall Code (Target) |
|---|---|---|
| Test Coverage (line/branch) | `>= 80%` | `>= 80%` (`>= 90%` for security/core domain) |
| Duplicated Lines | `<= 3.0%` | `<= 5.0%` |
| Vulnerabilities | `0` (Security Rating **A**) | `0` Critical/High |
| Bugs | `0` (Reliability Rating **A**) | `0` Blocker/Critical |
| Security Hotspots Reviewed | `100%` | `100%` |
| Code Smells / Maintainability | Rating **A** (debt ratio `<= 5%`), `0` Blocker/Critical | Rating **A** |
| Cognitive Complexity (per function) | `<= 15` | `<= 15` (SHOULD be `<= 10`) |

## Rules
1. MUST run SonarQube analysis on every pull request and main-branch build; a failed Quality Gate MUST block merge and release.
2. MUST achieve `>= 80%` test coverage on New Code. Do not inflate coverage with assertion-free tests.
3. MUST keep duplicated lines `<= 3.0%` on New Code; extract shared helpers or abstractions rather than copy-pasting logic.
4. MUST have `0` new Vulnerabilities, `0` new Bugs, and `100%` of new Security Hotspots reviewed and dispositioned before merge.
5. MUST keep Maintainability Rating **A** on New Code with `0` Blocker or Critical code smells.
6. MUST keep per-function Cognitive Complexity `<= 15` (SHOULD aim for `<= 10`). Use guard clauses, early returns, and cohesive helper methods to flatten nesting.
7. MUST NOT suppress findings (`// NOSONAR`, `@SuppressWarnings`) without an inline justification explaining why the finding is a false positive or accepted risk, approved during code review.
8. MUST restrict `sonar.coverage.exclusions` strictly to generated code, pure DTOs/records without logic, and bootstrap wiring—never exclude business or security logic.

## Examples
```java
// GOOD: low cognitive complexity via guard clauses and extracted helpers
public BigDecimal calculateDiscount(Order order) {
    if (order == null || order.items().isEmpty()) {
        return BigDecimal.ZERO;
    }
    if (!order.customer().isEligibleForDiscount()) {
        return BigDecimal.ZERO;
    }
    return applyTierRules(order.subtotal(), order.customer().tier());
}

// BAD: deep nesting (high cognitive complexity) + unjustified suppression
public BigDecimal calculateDiscount(Order order) { // NOSONAR
    if (order != null) {
        if (!order.items().isEmpty()) {
            if (order.customer().isEligibleForDiscount()) {
                for (Item i : order.items()) { /* deeply nested branches */ }
            }
        }
    }
    return BigDecimal.ZERO;
}
```

## Tooling
- CI: SonarQube / SonarCloud scanner (`sonar-scanner`, Maven/Gradle plugin) with `sonar.qualitygate.wait=true`.
- Branch Protection: require the SonarQube Quality Gate status check before merge.
- IDE: SonarLint connected mode so developers catch issues before pushing.
