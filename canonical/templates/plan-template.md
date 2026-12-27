# Implementation Plan: [Brief Description]

**Parent Spec:** specs/[spec-name].md
**Status:** Draft
**Approvals:** [Verdict] by [Role] on [date] — plan review runs per
review-ceremony.md "Plan Approval" (PM primary, Architect or Researcher secondary).

---

## Objective

[One sentence: the outcome of this plan, aligned with the parent spec.]

---

## Tasks

<!-- 3-5 rows expected (planning-artifacts.md). Exactly one row at `doing` — that is the
     current-task marker the session protocol and handoff read. -->

| # | Task — what changes | Expected result | Verification | Status |
|---|---------------------|-----------------|--------------|--------|
| 1 | [File or surface touched, and the change made] | [Observable outcome] | [Command or check that proves it] | todo |
| 2 | [File or surface touched, and the change made] | [Observable outcome] | [Command or check that proves it] | doing |

### Example row — from this repository (remove when instantiating)

| # | Task — what changes | Expected result | Verification | Status |
|---|---------------------|-----------------|--------------|--------|
| 1 | `adapters/<agent>/adapter.yaml` gains a rendered field; `bin/harness/renderer.py` projects it from canonical input | The field appears in every `build/<agent>/` artifact, with device values left parameterized as env slots, never baked in | `python bin/harness/cli.py build` succeeds; `python bin/harness/cli.py doctor` reports `build is fresh`; `python -m pytest tests -q` green | doing |

---

## Validation

- [ ] Every task row shows its verification passing
- [ ] Plan review completed per review-ceremony.md "Plan Approval" (PM primary +
      Architect/Researcher secondary); rejection, if any, cites concrete constraints or evidence
- [ ] Implementation review evidence recorded per review-ceremony.md "Review Evidence & Workflow"
