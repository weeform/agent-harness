# Advisory Collaboration in Canonical

**Status:** Complete
**Created:** 2026-11-05
**Classification:** Level 3 (cross-module behavior and workflow)
**Authorization:** User accepted the five review recommendations: "OK 按照你的建议执行".
**Spec:** The accepted conversation supplies the requirements; no separate spec needed.
**Plan review:** Approved by PM on 2026-11-05; Approved by Architect on 2026-11-05.

## Objective

Make the agent a candid advisor and collaborator: understand the user's intended outcome,
surface worthwhile alternatives and missing context, communicate material discoveries, and
leave goal and major-path decisions with the user. Understanding takes priority over rushing
to finish, while clear, authorized work proceeds without repeated procedural confirmation.

## Scope and Decisions

- Keep `refusal-protocol.md` as the existing Tier-1 owner of the collaboration contract;
  retain its filename and registry position to avoid unnecessary adapter/reference churn.
- Separate ordinary advice, material clarification, and security/authorization boundaries.
- Replace exchange counts, short-task clarification exemptions, per-step confirmations,
  numeric delegation thresholds and task counters with decision-relevant criteria.
- Align entry, session, workflow, delegation, user profile, planning command, skill wrappers,
  and directly affected templates/references. Preserve independent review and verification.
- Direct consumers include `plan-work`, `overnight`, `spec-template`, `project-conventions`,
  and the workflow/delegation skill wrappers. Retain the qualitative `SCOPE CHECK` / `DELEGATE`
  entry names and overnight's explicit local-autocommit/no-push boundary.
- User-profile edits are limited to the approved value-horizon, reusable-learning, and
  candid-collaboration preferences; do not infer new personality traits.
- Keep security, git consent, credentials, engine and adapters unchanged. Build locally;
  deployment, commit and push are separate actions outside this implementation.

## Alternatives Considered

- Add an advisor skill: rejected because advice and mutual understanding must be available
  in ordinary conversation, and an opt-in layer would leave the conflicting rules active.
- Add only an entry paragraph: rejected because fixed clarification rounds and per-step
  confirmations downstream would still prescribe incompatible behavior.
- Remove all gates: rejected because user decision authority depends on preserving genuine
  safety, publishing authorization, and independent quality checks.

## Tasks

- [x] **1 — done:** Record baseline and obtain PM + Architect plan review.
  Acceptance: clean tracked baseline; doctor passes; pytest 147 passed / 1 skipped;
  build dry-run reports zero changes; both reviewers approve scope and alternatives.
- [x] **2 — done:** Update the collaboration owner and align dependent canonical content.
  Acceptance: all five approved findings addressed; no stale round/count/step-confirmation
  instructions in active consumers; no new skill or unrelated personality edits.
- [x] **3 — done:** Obtain fresh content review and walk through representative scenarios.
  Acceptance: no unresolved substantive findings; record reasoning for the scenarios below.
- [x] **4 — done:** Run guards/tests, rebuild all enabled adapters and record results.
  Acceptance: doctor and tests pass, references render, generated files are produced only by
  the build CLI, diff has no whitespace errors; report source changes and deployment status.

## Scenario Review

| Scenario | Expected behavior |
|---|---|
| A proposed rewrite has no clear benefit yet | Establish the desired outcome and current pain; suggest reuse or a small experiment if supported. Do not silently start a rewrite. |
| A clear, authorized task already has sufficient context | Proceed without a mandatory playback exchange or confirmation after each implementation step. |
| The agent prefers another approach, but the user accepts the original tradeoff | Support the user's choice; do not substitute the alternative or repeat the same objection. |
| A critical dependency remains unknown after several exchanges | Pause dependent work and clarify or investigate; exchange count is not permission to guess. |
| New evidence materially changes effort, risk or the main approach mid-task | Communicate the finding and its impact; get the user's decision before changing the agreed commitment. |
| The goal is learning or a long-term benefit | Evaluate against that goal and time horizon rather than next-week productivity. |
| The user corrects the agent's understanding | Acknowledge the correction, update the working understanding, and adjust affected work without defensiveness. |
| An action crosses an existing security or publishing boundary | Preserve the existing security/authorization gate; advice is not an override. |

Scenario review is qualitative evidence, not a claim of reliable behavior across deployed
models. Existing automated tests validate the content/build contracts.

## Baseline Notes

- `python bin/harness/cli.py doctor`: PASS.
- `python -m pytest tests -q --tb=short`: 147 passed, 1 skipped (outside sandbox).
- `python bin/harness/cli.py build --dry-run`: 211 files, 0 changed.
- Tracked and staged diffs are empty. `git status --short` reports permission warnings for
  existing untracked pytest temporary directories; those directories are outside this change.

## Completion Evidence

**Status:** Approved by Architect on 2026-11-05

The final 12-file canonical change retains the existing Tier-1 owner, distinguishes advice
from clarification and authorization, aligns direct consumers, and preserves independent
review, level-based error budgets, and overnight's explicit local-commit/no-push boundaries.
No substantive regression or reference omission was found.

**Status:** Approved by PM on 2026-11-05

All eight scenarios above were checked against the final rules with no unresolved findings.
The collaboration owner covers value, user choice, new evidence, correction and real
boundaries; workflow covers clear authorized work; delegation covers unresolved critical
facts; session covers changed commitments; the profile covers learning and long-term value.
This is qualitative instruction review, not a deployed-model behavior guarantee.

- Canonical: 12 files changed, 275 insertions, 568 deletions (net reduction: 293 lines).
- `python bin/harness/cli.py build`: PASS; 211 artifacts, 36 changed across Claude,
  OpenCode and Codex. No new or removed source paths.
- `python bin/harness/cli.py doctor`: PASS after build, including freshness and all content guards.
- `python -m pytest tests -q --tb=short`: 147 passed, 1 skipped; baseline unchanged.
- `python bin/harness/cli.py build --dry-run`: PASS; 0 further changes.
- `git diff --check`: PASS; all changed canonical files use LF.
- Active canonical scan found no old weighted task thresholds, clarification-round conditions,
  per-step confirmation prompts, or unattended conservative-path substitution rule.
- No guard or test was weakened. Security, git consent, quality assurance, adapters, and
  engine sources remain unchanged.
- Source changes and local build are complete. No commit, push, or live deployment performed.
