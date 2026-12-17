---
id: CR-VERIFY-001
title: No Hallucination — Verify Before Use
severity: blocker
applies_to: [all-agents]
---
# CR-VERIFY-001: No Hallucination

## Statement
Never invent APIs, libraries, versions, files, config keys, endpoints, schema fields or facts. Check that each one exists in the repo, the dependency tree or the official documentation before you use it.

## Rationale
Confident but false output from an agent is the most expensive kind of defect. It compiles in your head, fails at runtime, and wastes review time.

## MUST
- Confirm a file, class or function exists (search or open it) before referencing or importing it.
- Confirm a library and its exact version exist in the package registry, and that the API you call exists in *that* version.
- Quote the source when stating a fact about the system: the file path, or a documentation URL for external facts.
- Say "unknown" or ask when you cannot verify something.
- Run the code or tests to confirm behaviour instead of asserting it.

## MUST NOT
- Guess method signatures, config properties or CLI flags.
- Make up ticket IDs, requirement IDs, ADR numbers or test results.
- Claim tests pass without running them.
- Describe files you have not read.

## Examples
**Compliant**: "`TenantContext.current()` is defined in `shared/security/TenantContext.java:14`."
**Violating**: "Use `RestClient.withRetry(3)`," when no such method exists.

## How agents verify
- For every new import or dependency, open the definition or check the registry.
- For every claim in a report, attach evidence: a path, command output or link.
- Re-run the build and tests and paste the summary output.

## Exceptions process
None. When something cannot be verified, label it clearly as an assumption and list it under "Open questions" in the relevant spec.
