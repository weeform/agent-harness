# Quality Assurance

## STOP-AND-REVIEW Protocol (MANDATORY)

Significant changes require a fresh-context review before commit.

### Before ANY Commit

The lane comes from `{{ref:scripts/commit-lane.py}}` on the staged diff — never narrowed by hand:

- `skip` — docs, data and housekeeping files only: commit directly.
- `review` — any security, instruction, schema, code, config/build/dependency or test file:
  obtain a fresh-context review of the actual change, resolve the findings, then commit. An
  approved spec or plan is an input to that review, never a substitute for it. No completion
  without review evidence; a user override is the only exception (quote their words or the
  criterion that let it through).
- `ask` — the classifier hit a file type it does not recognise: ask the user, do not guess.
- If the script cannot run (not deployed, not a git repo, no `python`), the lane is `review`.

Stage what will be committed, then classify: the lane is read from the staged diff, and the committed diff must be the classified, reviewed one plus only two things — the fixes its review asked for, and the record the command itself writes (a log entry, a ledger), which is classified again. Anything else staged afterwards means classifying and reviewing again.

Mixed commits take the highest lane. `/user:commit` and `/user:overnight` enforce this gate.

## Verification-Driven Changes

Before edit: capture baseline checks. After edit: run equivalent or stronger checks, compare
the delta, report the results.

Prefer, in order: functional validation on the real target > existing automated tests >
build/lint/static checks > manual inspection (fallback only).

Reviewer selection, the four review objects, review evidence format, spawn template, spec/plan
approval, verification evidence format: `{{ref:principles/memory/review-ceremony.md}}` — load
when a review or a spec/plan approval is actually being run.
