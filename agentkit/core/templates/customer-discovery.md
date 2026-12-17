---
status: Draft # Draft | In Review | Approved (Human only)
product: <product-name>
owner: <human-owner>
version: 0.1.0
---
# Customer Discovery & Interview Log: <Product / Initiative Name>

> Stage 0 (optional) artifact capturing raw customer evidence, validated hypotheses, and scope implications that feed directly into `01-requirements.md` (`DISC-xxx` → `REQ-xxx`).

## 1. Target Personas

| Persona ID | Role / Title | Context & Environment | Primary Goal | Key Constraints |
|---|---|---|---|---|
| `PER-001` | `<Role A>` | `<team size, tools, workflow>` | `<what success looks like>` | `<time, compliance, budget>` |
| `PER-002` | `<Role B>` | `<team size, tools, workflow>` | `<what success looks like>` | `<time, compliance, budget>` |

## 2. Interview Log (`DISC-xxx`)

Record concrete, non-leading observations from customer interviews, shadowing sessions, or support tickets. Link validated findings to downstream requirements (`REQ-xxx`) once `requirements.md` is drafted.

| ID | Date | Role (`PER-xxx`) | Pain Point | Current Workaround | Verbatim Quote | Severity | Linked `REQ-xxx` |
|---|---|---|---|---|---|---|---|
| `DISC-001` | YYYY-MM-DD | `<Role A>` | `<specific recurring friction>` | `<spreadsheet / manual step / tool>` | `"<exact customer quote>"` | High / Med / Low | `REQ-001` |
| `DISC-002` | YYYY-MM-DD | `<Role B>` | `<specific recurring friction>` | `<manual workaround>` | `"<exact customer quote>"` | High / Med / Low | `REQ-002` |

## 3. Validated Hypotheses vs. Open Assumptions

### Validated Hypotheses
| Hypothesis ID | Statement | Supporting Evidence (`DISC-xxx`) | Confidence |
|---|---|---|---|
| `HYP-001` | `<Belief validated by multiple interviews>` | `DISC-001`, `DISC-003` | High |

### Open Assumptions (Unvalidated / Risky)
| Assumption ID | Statement | Risk if Wrong | Validation Plan | Owner |
|---|---|---|---|---|
| `ASM-001` | `<Unproven assumption about user behavior or willingness to adopt>` | High / Med / Low | `<prototype test / follow-up interview>` | `<human>` |

## 4. MVP Scope Implications

Summarize how discovery evidence shapes the initial release boundary before entering Stage 1 (`01-requirements.md`).

- **Must-Have for MVP (Directly backed by High-severity `DISC-xxx`):**
  - `<Capability 1>` (evidence: `DISC-001`)
  - `<Capability 2>` (evidence: `DISC-002`)
- **Explicitly Deferred Post-MVP (Low-severity, niche, or unvalidated `ASM-xxx`):**
  - `<Deferred capability 1>` — rationale: `<why it waits>`
- **Kill / Pivot Signals:**
  - `<Measurable signal that would invalidate the MVP direction>`

## Change Log

| Version | Date | Author | Summary |
|---|---|---|---|
| 0.1.0 | YYYY-MM-DD | `<author>` | Initial discovery log |
