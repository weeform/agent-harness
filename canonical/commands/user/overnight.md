---
model-invocable: false
description: Overnight unattended mode (manual /user:overnight invocation only); advances within goals and paths already explicit, local commits authorized; keeps security and review requirements
argument-hint: "[task description]"
allowed-tools: Read, Edit, Write, Glob, Grep, TodoWrite, Agent, Bash(git *), Bash(npm *), Bash(pnpm *), Bash(yarn *), Bash(npx *), Bash(python *), Bash(pytest *), Bash(pip *), Bash(cargo *), Bash(go *), Bash(make *), Bash(dotnet *), Bash(mvn *), Bash(ls *), Bash(cat *), Bash(rg *)
---

# Overnight Unattended Mode (/user:overnight)

> Manual invocation only. This command carries `model-invocable: false`; the model never enters
> this mode on its own.

## What This Mode Overrides

Within this session, the three standing rules below are explicitly overridden and outrank them:

| Overridden rule | Where | Behavior in this mode |
|---|---|---|
| The "(A commit / B commit & push)" confirmation | `{{ref:principles/memory/git-conventions.md}}` → Consent Gate (IMPORTANT) | No longer asked; commit directly, never push |
| Writing a `[commit]` log entry when committing | `{{ref:principles/memory/session-protocol.md}}` → End (carried out by `/user:commit` step 8) | Overnight commits directly and does not go through `/user:commit`, so no entry is written; backfill via the `/log` skill after the morning audit |
| Prompting for a Handoff at phase completion or past half the context | `{{ref:principles/memory/session-protocol.md}}` → Handoff | No prompt, no waiting on a reply; phase state is written to `DECISIONS.md` as it happens, so an interruption resumes from it |

Every other rule stays in force. The ones most likely to collide with this mode:

| Rule still in force | Where | What it means here |
|---|---|---|
| Never stash, discard, or commit the user's changes on their behalf | `{{ref:principles/memory/git-conventions.md}}` → Worktree State | Stop when there are user changes (startup step 3); no stash, no clean |
| Independent review before commit | `{{ref:principles/memory/quality-assurance.md}}` | A `review`-lane commit still gets its fresh-context review first; an `ask` lane, or a review that cannot run, is treated as a blocker — no guessing, no skipping on your own |
| The user decides the goal and the main path | `{{ref:principles/memory/refusal-protocol.md}}` | Questions that need the user are recorded as blockers; running unattended is not a reason to switch the main path unilaterally |
| Security boundaries | `{{ref:principles/memory/security.md}}` | Destructive operations, remote writes, and credential files remain forbidden |

Before starting, use `{{ref:principles/memory/refusal-protocol.md}}` to clarify any gap that could
change the goal, the main path, the committed cost, or the risk — with no cap on the number of
questions. With sufficient context, start directly; when a question that needs the user comes up
mid-run, record a blocker. Running unattended is not a reason to change the main path unilaterally.

## Startup (run once, 6 steps)

1. Confirm this is a git repository: `git rev-parse --show-toplevel`. On failure, stop and say so.
2. Take the date: `python "{{env:WORKSPACE}}/scripts/area.py" now --format %Y%m%d` (Beijing time;
   the session shell runs TZ=UTC, where `date` is off by 8 hours; if `area.py` errors or prints
   nothing, stop — do not build a malformed branch name).
3. Starting-point check (a hard gate, before the worktree): run `git status --porcelain` in the
   current working tree and record the output as the **starting state**.
   - Empty: the start is clean; continue.
   - Not empty: there are uncommitted or untracked changes. Stop and print `OVERNIGHT_BLOCKED`
     with these paths listed, for the user to commit or move them first. No stash, no clean, no
     committing on their behalf.
   - The only exception: the user has explicitly said, in the task description or this session,
     "open a separate worktree and leave these changes alone". Then only the worktree of step 4 is
     allowed (starting from HEAD, without those changes). Overnight never works on top of them.
4. Open a working branch:
   - Separate worktree (preferred): in the repository root run
     `git worktree add ../<repo-dir-name>-overnight -b overnight/<date>`, and record its absolute
     path with `git -C <worktree path> rev-parse --show-toplevel`. From then on every file
     operation and command uses absolute paths under that root — no relative paths, no writes into
     the original working tree. An existing overnight worktree is never removed or pruned (the
     morning audit needs it). Continue at step 5.
   - Current working tree (only when the starting state was empty **and** the worktree could not
     be created): if the current branch is `main` / `master`, run
     `git checkout -b overnight/<date>`; if that fails (the branch already exists, say), stop and
     print `OVERNIGHT_BLOCKED` — never continue on `main`. If the starting state was not empty and
     the worktree failed: stop and print `OVERNIGHT_BLOCKED`.
   - The fallback to the current working tree is never silent: record the fallback and why the
     worktree failed in `DECISIONS.md` (step 5), and note it in the final message (execution rule 8).
5. Open the ledger: create `DECISIONS.md` if it does not exist, append if it does (execution
   rule 4). Record three things: the start time
   (`python "{{env:WORKSPACE}}/scripts/area.py" now`, the same time source as step 2) and the task
   objective; the repository root (step 1's output), the working directory (the absolute path
   recorded at step 4 — the repository root on fallback), and the starting state of step 3
   verbatim (it will be compared before a commit; it must not live only in context); and, if
   step 4 fell back, the fallback and its reason.
6. Begin executing within the scope that is explicit and authorized. While running, never wait for
   interactive input; anything that needs the user is handled as a blocker.

A worktree carries no ignored files (dependencies, local configuration): rebuild them the
project's own way when missing; anything involving credentials is a blocker.
In the worktree — or on a branch cut from `main` / `master` — the changes sit on
`overnight/<date>`; on a fallback feature branch in the current working tree, they sit on that
branch. The morning reviews them in one pass.

## The Commit Sequence (every working phase walks it)

This command carries explicit authorization for local commits; no per-commit confirmation is
needed. The sequence itself is fixed, and it is part of the review gate: the commit-lane script
judges the staged diff, so taking the lane before staging yields `lane: none` — and unreviewed
content would be committed.

In what follows `<working dir>` is the absolute path recorded at startup step 4 (the current
working tree's absolute path on fallback), and `<original tree>` is the repository root from
startup step 1. Every command names its directory explicitly and never relies on the shell's
current directory: run elsewhere, it reads someone else's index. The **index fingerprint** is the
output of
`git -C "<working dir>" -c core.quotePath=true diff --cached --raw --no-abbrev --no-renames | git hash-object --stdin`;
it corresponds to every path, mode and content in the index. Take both fingerprints in the same
shell (PowerShell 5.1's pipe adds `\r\n` to every line, so a fingerprint taken in another shell
does not match).

`DECISIONS.md` is the ledger, and the only path outside this task's changes allowed into the
index: it is not part of step 2's list and is staged only at step 8, right before the commit.
Write the ledger as things happen, and tag every entry with the fingerprint it belongs to:
step 4 writes "fingerprint <value>", step 5 "fingerprint <value> lane <value>", step 6
"fingerprint <value> review <verdict> context <value>". After an interruption (a compacted
context, say), resume from the ledger: the not-yet-committed part of it is this phase's record,
and only when its last fingerprinted entry reads "fingerprint <current fingerprint> lane skip" or
"fingerprint <current fingerprint> review Approved" may the phase continue at step 7; otherwise
the phase restarts at step 1.

1. **Verify**: run the checks this phase requires.
2. **Identify this task's changes**: only paths created, modified, moved or deleted by this run,
   and not in startup step 3's starting state. A clean start does not mean nobody wrote during the
   run. These are the run's own but not the task's changes: the ledger `DECISIONS.md` (staged
   separately at step 8), `BLOCKED.md` (never committed), build artifacts, logs and temp files of
   background commands (kept in the working directory), and anything left behind by a phase
   blocked at step 6 (for morning review). Every other path listed by
   `git -C "<working dir>" status --porcelain` — including ones that appeared during the run — is
   not this task's: in the separate worktree, do not stage or commit them; record them in
   `DECISIONS.md` and list them in the final message. On fallback to the current working tree,
   stop and print `OVERNIGHT_BLOCKED` (this is the user's tree; someone is writing in it). Append
   this phase's identified paths to `DECISIONS.md`, written relative to the working directory root
   (`a/b.md`), matching git's output; a path changed and changed back does not join the list. If
   the list is empty (the phase changed no task files — a decision-only phase, say — or it was
   already committed before the interruption), steps 3–7 have nothing to act on and step 8 commits
   the ledger alone.
3. **Stage**: `git -C "<working dir>" add -- <paths>`, one by one from step 2's list; never
   `git add -A` or `git add .`. If this phase has returned to this step more than three times (the
   fifth time reaching it), treat it as a blocker (execution rule 7) and stop retrying. After
   staging, `git -C "<working dir>" -c core.quotePath=false diff --cached --name-only --no-renames`
   must equal step 2's list (both the old and the new path of a rename are in the list; under
   PowerShell 5.1 set `[Console]::OutputEncoding` to UTF-8 first, or non-ASCII paths are decoded
   by the code page and will not match the list):
   - Extra paths I staged — this `git add` swept in a directory, say, or a path changed back but
     staged earlier, or a `DECISIONS.md` left staged by a run that stopped at step 8: unstage with
     `git -C "<working dir>" restore --staged -- <paths>` and compare again. Only unstage what I
     staged.
   - Extra paths I did not stage: someone else is using this index. Stop and print
     `OVERNIGHT_BLOCKED`.
   - Missing paths: the `git add` failed. Handle its error; never continue with a short list.
4. **Look at the staged diff**: `git -C "<working dir>" diff --cached`; keep the full output for
   the reviewer at step 6 (not a file list). Take the index fingerprint and write
   "fingerprint <value>" into the ledger.
5. **Take the lane**: `python {{ref:scripts/commit-lane.py}} --repo "<working dir>"` (the script
   path unquoted — `~` must expand); write "fingerprint <value> lane <value>" into the ledger.
   `lane: none` means step 3 did not take effect; go back to step 3.
6. **Independent review** (when the lane is `review`): a fresh-context review per
   `{{ref:principles/memory/quality-assurance.md}}`; the reviewer's prompt states the working
   directory's absolute path (in the separate worktree it is not the current directory). Write the
   verdict and the reviewer report's context (`fresh` / `inherited` / `unknown`, per
   `{{ref:principles/memory/review-ceremony.md}}` "Review Evidence & Workflow") as
   "fingerprint <value> review <verdict> context <value>". `inherited` is not a pass: redo the
   review with one that starts clean; `unknown` is recorded and counts as usual.
   - `Approved`: proceed to step 7.
   - `Approved with changes`: fix the findings, re-stage with
     `git -C "<working dir>" add -- <fixed paths>`, and return to step 1 — fixed code is verified
     again, and a changed index takes a new lane. On reaching this step again, review as usual
     (execution rule 1): changes confined to the findings get a review limited to confirming the
     findings resolved; anything that brings in paths or changes beyond the findings is handled as
     a new round of review.
   - `Rejected`, findings that cannot be resolved, an `ask` lane, or a review that cannot run:
     treat as a blocker (execution rule 7) — no guessing, no skipping. Unstage this phase's paths
     with `git -C "<working dir>" restore --staged -- <paths>`, leaving the working tree untouched
     so they do not mix into a later commit.
7. **Confirm what will be committed is what was reviewed**:
   - The index fingerprint equals the latest fingerprinted entry in the ledger. A mismatch means
     the index changed since: go back to step 3, redoing the list comparison first.
   - No staged path has unstaged modifications:
     `git -C "<working dir>" diff --name-only -- <staged paths>` prints nothing (each path its own
     quoted argument, or a path with spaces is split and silently skipped). Output means a fix or
     change never reached the index, and the commit would carry the pre-review version: back to
     step 3.
   - In the separate worktree, rerun `git -C "<original tree>" status --porcelain` and compare
     with the starting state. Starting state empty but different: stop and print
     `OVERNIGHT_BLOCKED` with the differences — a clean tree gained changes; this run may have
     written files into the wrong directory. Starting state not empty: record only the differences
     in `DECISIONS.md`, without stopping — that is the user's own tree, and they may still be
     working in it.
8. **Commit**: `git -C "<working dir>" add -- DECISIONS.md`, then run
   `python {{ref:scripts/commit-lane.py}} --repo "<working dir>"` again. `lane: none`: the list
   was empty, so even the ledger has nothing new — nothing to commit this phase; continue to the
   next phase. If the list is not empty, the index was emptied: back to step 3. Otherwise it must
   list `DECISIONS.md` as `docs`, with the lane from step 5 (`skip` when the list was empty), and
   the paths it lists, `DECISIONS.md` aside, must equal what step 3 staged. When the list is not
   empty, check once more that the index still holds the reviewed set besides the ledger:
   `git -C "<working dir>" -c core.quotePath=true diff --cached --raw --no-abbrev --no-renames -- . ':(exclude)DECISIONS.md' | git hash-object --stdin`
   must equal the latest fingerprinted entry's fingerprint. If it does not, do not commit:
   `git -C "<working dir>" restore --staged -- DECISIONS.md`, and back to step 3. Then
   `git -C "<working dir>" commit -m "<type>: <one-line summary>"`, with the review verdict and
   context in the commit body.

Commit when a phase is done; never pile up uncommitted changes: if the context is compacted or the
run is interrupted, finished work is not lost. Keep commit scopes clear, for the morning's review.
`BLOCKED.md` is not committed — it stays in the working directory for the morning audit.

## Task

$ARGUMENTS

## Execution Rules

1. This command carries explicit authorization for local commits; no per-commit confirmation.
   Every working phase walks steps 1–8 of the commit sequence before the next phase: no skipped
   steps, no reordering (the only exception: an empty list at step 2 goes straight to step 8); the
   lane (step 5) is never omitted, and the independent review (step 6) is never omitted when the
   lane is `review`.
2. Never push, never open a PR, never any remote write. Remote sync is the user's own manual work
   in the morning.
3. No interactive commands: no `git rebase -i`, no `git add -p`, no commit without `-m`, nothing
   that waits on stdin. Set `GIT_EDITOR=true` when an editor is needed.
4. Decisions land in files. Append every non-obvious choice to `DECISIONS.md`: what was done, why,
   and which alternatives were rejected, and why. This is the morning audit's entry point.
5. Roll back with revert, never `reset --hard`. Committed history stays traceable.
6. Do not sit out a long command's timeout: a build or test expected to take over 5 minutes runs
   in the background with its output redirected to a log file, then poll the result — never wait
   in the foreground.
7. Blockers: missing credentials, contradictory requirements, missing key facts, or a new
   discovery that would change the goal, the main path, or a committed cost or risk — write
   `BLOCKED.md` (finding / impact / what was tried / recommendation / what the user must decide).
   Stop the work that depends on the decision; only work that is clearly independent and
   authorized may continue. Three consecutive failures of the same kind stop under the same rule —
   no repeated retries.
8. Completion: when everything is done and this task's own changes are all committed, print
   `OVERNIGHT_DONE` on its own line in the final message; when blocked, print `OVERNIGHT_BLOCKED`.
   In both cases attach the working directory's absolute path and its `git status --porcelain`
   output, so the morning can see what was left uncommitted; on a fallback run, note the fallback
   and its reason.

## Morning Audit Checklist (for the user to review; do not run this)

When it ran in a worktree, run these in that directory, or check out the `overnight/<date>` branch
first. A blocked run leaves uncommitted content behind (including `BLOCKED.md`) that `git log`
cannot see, so look at `git status` first. `git worktree remove` requires a clean worktree: deal
with the uncommitted content before removing it, and never with `--force`.

```bash
git status --porcelain -uall                      # uncommitted content (present when blocked)
git log --oneline <base>..HEAD
git diff <base>...HEAD --stat
git branch -r --contains HEAD                    # no output = this HEAD was never pushed
cat DECISIONS.md
cat BLOCKED.md
```

Backfill the night's `[commit]` entries via the `/log` skill after the audit.

## Guardrails

- Takes effect only after an explicit `/user:overnight` invocation. It expires when the session
  ends or the user says "exit overnight mode"; it never carries across sessions.
- Never touch: `.env` and any credential files, `{{home}}/`, `.git/config`, CI secrets.
- No destructive operations: `rm -rf`, `git reset --hard`, `git clean -fd`, force pushes, dropping
  databases. When a rollback is needed, use `git revert`.
- For an architecture-level choice the user has not authorized, mark `NEEDS-REVIEW` in
  `DECISIONS.md` and lay out the options and trade-offs under the blocker rules. "The most
  conservative option" is not a substitute for the user's decision; a design already authorized
  may proceed.
- The tool pre-authorization is this mode's widest security exposure (interpreters such as
  `Bash(python *)` above all). The separate worktree (startup step 4) isolates the working tree,
  not the permissions: isolating those too means a container. Before running on the primary
  machine, confirm a remote backup exists or the work has been pushed to a throwaway branch.
