---
id: BUG-XXXX
title: <Concise summary of the defect>
severity: major # blocker | critical | major | minor
status: Open # Open | In Progress | Fixed | Verified | Won't Fix
module: <module-id-and-name>
found_in: <stage / environment / commit-sha>
related_spec_ids: [<REQ-xxx>, <AC-xxx>, <T-xxx>]
reported_by: <name-or-agent>
reported_at: YYYY-MM-DD
---
# BUG-XXXX: <Concise Title>

## Summary

Clear description of the unexpected behavior and its impact.

## Expected Behavior

What the approved spec (`REQ-xxx` / `AC-xxx` / `design.md`) requires.

## Actual Behavior

What actually happened, including exact error messages, HTTP status codes, or logs (redacted of secrets/PII).

## Steps to Reproduce

1. Preconditions (tenant, role, seed data, environment).
2. Exact command, API request, or UI action.
3. Observed failure.

## Evidence

```text
<Minimal failing test output, stack trace, or command output>
```

## Root Cause Analysis

*(Fill in during investigation.)*

## Fix & Regression Test Plan

- **Failing regression test to write first:** `<test file and case>`
- **Fix summary:** `<minimal change required>`
- **Spec amendment needed?** Yes (trigger `workflows/change-request.md`) / No

## Verification

- [ ] Regression test reproduced the bug before the fix.
- [ ] Fix passes regression test and full test suite.
- [ ] Verified by: `<human-or-verifier>` on `YYYY-MM-DD`.
