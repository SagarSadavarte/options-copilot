---
id: CR-DDD-001
title: Domain-Driven Design Discipline
severity: major
applies_to: [all-agents, domain-code, design-specs]
---
# CR-DDD-001: DDD Discipline

## Statement
Code follows the project's bounded contexts and aggregate model. Each aggregate belongs to exactly one bounded context and is changed only through its own commands and invariants.

## Rationale
Clear boundaries stop the codebase turning into a big ball of mud. Business invariants stay enforced in one place, and teams and services can evolve independently.

## MUST
- Use the ubiquitous language from the project's domain model for class, method, event and API names.
- Keep one aggregate in one bounded context, and one bounded context in one service or module.
- Enforce invariants inside the aggregate root. Change state only through intention-revealing methods (`approve()`, `close()`), not setters.
- Change only one aggregate per transaction. Coordinate across aggregates with domain events or a saga/process manager.
- Refer to other aggregates **by ID**, never by object reference across boundaries.
- Keep domain logic free of framework, persistence and transport concerns (hexagonal / ports-and-adapters layering).
- Use value objects for concepts with no identity (Money, Period, TenantId).
- Translate between contexts with an anti-corruption layer or published language.

## MUST NOT
- Share database tables, schemas or ORM entities across bounded contexts.
- Put business rules in controllers, repositories or DTO mappers.
- Build anaemic aggregates that expose public setters for invariant-bearing state.
- Invent new aggregates or contexts without an approved design or ADR.

## Examples
**Compliant**
```java
plan.approve(approverId, clock);   // aggregate checks status & emits PlanApproved
```
**Violating**
```java
plan.setStatus("APPROVED"); planRepo.save(plan); otherAggregateRepo.save(x); // 2 aggregates, no invariant
```

## How agents verify
- Check that new types match terms in the project's domain model or glossary.
- Check that domain packages do not import infrastructure packages (run architecture tests such as ArchUnit, if present).
- Count the aggregates saved per transaction or handler: it should be exactly one.

## Exceptions process
A deviation needs an ADR approved by the architect persona's human owner. Read models and projections may join data from several contexts, but they stay read-only.
