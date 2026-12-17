---
id: CR-TDD-002
title: Red-Green-Refactor Cycle
severity: major
applies_to: [all-agents, production-code]
---
# CR-TDD-002: Red → Green → Refactor

## Statement
Do implementation work in short cycles. **Red**: write one failing test. **Green**: make it pass with the simplest code that works. **Refactor**: improve the design while every test stays green.

## Rationale
Small steps keep the change set easy to review. A test that fails before it passes proves it actually tests something. Refactoring only on green keeps behaviour stable.

## MUST
- **Red:** run the new test and see it fail *for the expected reason* (an assertion, not a compile or setup error).
- **Green:** write the minimum code needed. Do not add speculative generality.
- **Refactor:** remove duplication, improve names and enforce layering, with every test green after each step.
- Keep cycles small. One behaviour per cycle is ideal.
- Record the cycle briefly in the task notes or commit body when it helps reviewers.

## MUST NOT
- Mix refactoring with new behaviour in the same step.
- Refactor while any test is red.
- Skip the red step by writing the test after the code and assuming it would have failed.

## Examples
**Compliant cycle**
```text
RED     test should_emit_event_on_create → fails: expected 1 event, got 0
GREEN   aggregate.create() registers CreatedEvent → passes
REFACTOR extract EventFactory; all 42 tests green
```
**Violating**
```text
Wrote 400 lines of service + tests at once; tests pass first run (never seen red)
```

## How agents verify
- The task log or commit history shows the test failing before it passes.
- Refactor-only commits (`refactor:`) change no test assertions.

## Exceptions process
Purely mechanical changes (renames done by IDE tooling, formatting, dependency bumps) can skip the red step. Mark the commit `chore:` or `refactor:` and make sure the suite passes.
