---
id: CR-DEP-001
title: Dependency Governance
severity: major
applies_to: [all-agents, build-files]
---
# CR-DEP-001: Dependency Governance

## Statement
Add a new dependency (library, plugin, service, container image) only when the approved `design.md` lists it under "Dependencies added", with a justification.

## Rationale
Every dependency adds supply-chain risk, licence obligations and long-term maintenance work. Agents tend to pull packages in too freely.

## MUST
- List each new dependency in `design.md` with its name, exact version, licence, purpose and alternatives considered.
- Pin versions, or use the project's BOM or version catalog.
- Check that the package exists, is actively maintained and has no critical CVEs.
- Prefer the standard library and dependencies the project already uses.
- Check licence compatibility with the project policy (default allow-list: MIT, Apache-2.0, BSD, MPL-2.0).

## MUST NOT
- Add dependencies that the design does not list.
- Use unpinned or floating versions (`latest`, `*`, `+`) in production builds.
- Add a package for trivial functionality you can write in a few lines.
- Introduce copyleft (GPL/AGPL) dependencies without explicit legal approval.

## Examples
**Compliant**: `design.md` lists `resilience4j-retry 2.2.0, Apache-2.0, retries for outbound HTTP`, and the build file adds exactly that.
**Violating**: The agent adds `left-pad@latest` to format one string.

## How agents verify
- Diff the build files (`pom.xml`, `build.gradle`, `package.json`, `requirements.txt`, …) against the design's dependency list.
- Run the dependency or vulnerability scan command from `project.yaml`.

## Exceptions process
Security patch bumps of an existing dependency can go ahead as a `chore(deps)` commit if tests pass. Note them in the PR. Anything else goes through `workflows/change-request.md`.
