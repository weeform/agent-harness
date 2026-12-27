---
model-invocable: false
description: Smart commit workflow with conventional commit message generation
allowed-tools: Bash, Read, Grep, AskUserQuestion
---

Perform a smart commit workflow:

1. **Check Status**
   Run `git status` to see staged and unstaged changes

2. **Stage What Will Be Committed** (if nothing is staged)
   Show unstaged changes and ask what to stage, or offer `git add -A`; then stage the agreed paths.

3. **Inspect the Staged Diff**
   Run `git diff --cached` to understand what's being committed, and keep its full output for the
   reviewer at step 4. From here on the index is what gets reviewed and committed: nothing else is
   staged into it, except what step 4 and step 8 allow. Record the staged diff's fingerprint, the
   output of `git -c core.quotePath=true diff --cached --raw --no-abbrev --no-renames | git hash-object --stdin`
   (taken in the same shell both times: PowerShell 5.1's pipe adds `\r\n` to every line, so its
   value differs from Git Bash's): step 8 checks that the index still holds this diff. If the value
   is no longer at hand by then, go back to step 3 — a value taken there would vouch for a diff
   nobody reviewed.

4. **Review Gate**

   Run `python {{ref:scripts/commit-lane.py}}` (no quotes — `~` must expand). It reads the
   staged diff and prints the lane plus the class of every file. Do not classify by hand — the
   script is the single source of the significance criteria. The lane describes **the index**.
   If anything else is staged after this point, go back to step 3: running the script again is not
   enough, because the review and the user's confirmation were given for the earlier diff.

   - **`lane: none`** — nothing staged: go back to step 2.
   - **`lane: skip`** — proceed to step 5.
   - **`lane: review`** — require implementation-review evidence for the staged change itself:
     - What counts: a fresh-context reviewer's verdict on the staged diff — a reviewer subagent's verdict, or an explicit "LGTM" / "approved" for this diff after it was shown. A reviewer is an agent or a person who did not write the change and is not the user; the user's approval is never review evidence.
     - What does not: approval of the plan or of the approach, wherever it was given. The user's go-ahead without a reviewer's verdict is an override, not evidence — record it as `Review skipped: <their words>` (step 5).
     - The reviewer's context: the evidence records whether the reviewer reported holding the parent conversation or the reasoning behind the change — `fresh` (neither), `inherited` (either: a fork of this session, or stored notes) or `unknown` (it cannot tell). `inherited` is not the verdict this lane needs: spawn one that starts clean. `unknown` is recorded and counts, and is shown at step 7.
     - Plan-based commits: an approved plan header (`**Status:** [Approved|Approved with changes] by [Role] on [Date]`) approves the approach, not the change. It is an input to the review — hand the reviewer the objective and the approved plan, and have the diff checked against both — never a substitute for it. See `{{ref:principles/memory/review-ceremony.md}}` "Four Review Objects".
     - No evidence → display "Significant changes detected (lane: review). Review required before commit.", suggest spawning the reviewer, and do not proceed until the user confirms. A `Rejected` verdict blocks the commit.
     - After the verdict. `Approved with changes`: fix the findings and stage the fixes with `git add -- <paths>` — a fix left in the working tree would commit the pre-fix version — then go back to step 3, where the fixed diff is fingerprinted and classified again. A fix that stays within the findings needs no second review; one that brings in paths, or changes, the reviewer did not ask for is reviewed again before step 7.
   - **`lane: ask`** — the classifier could not classify a file. Ask at step 7; do not guess a lane.
   - **If the script cannot run** (not deployed, not a git repo, no `python`): treat the lane as `review`.

   **User override:** an override is not a silent bypass. Whatever the lane, record it as
   `Review skipped: <reason>` in the commit message (step 5), quoting the criterion that applies
   or the user's own words ("just commit" alone is not a reason).

5. **Generate Commit Message**
   Create a conventional commit message:
   - Type: feat, fix, docs, style, refactor, test, chore
   - Scope: affected area (optional)
   - Description: imperative mood, lowercase, no period
   - Body: explain what and why (if non-trivial)

   **If the user overrode the gate (from step 4):**
   Add to the commit message body: `Review skipped: [reason]` — the criterion that applies or the
   user's own words. `lane: skip` is not an override and needs no such line.

6. **Co-Author Lines**
   Follow `{{ref:principles/memory/identity.md}}` — never add by default; only when the target repo's own instructions explicitly require one

7. **Get User Confirmation (REQUIRED)**
   In one message, show the diff summary (files + what changed), the `lane:` line from step 4 and — for `lane: review` — the reviewer's context (`fresh`, `inherited` or `unknown`), the proposed commit message, and — when the log lives in this repository — a note that the commit's own log entry will be added to the same commit, then ask: **(A commit / B commit & push / hold — don't commit yet)**
   - If step 4 returned `ask`, include: `Classifier could not classify <files> — review first, or commit directly?` Choosing "commit directly" is an override and gets the `Review skipped:` line from step 5.
   - A — `git commit` only; staging happened at step 2, and staging more now means going back to step 3
   - B — A + `git push` in the same run; push is consented here, never asked separately later
   - "Edit message" — ask for corrections, return to step 5
   - Hold/Cancel — leave the work uncommitted in the working tree

   **Consent must target the commit itself, after the diff is shown.** An approval of the plan or approach ("go", "continue", "do them all") is NOT commit consent — no matter how obvious the commit seems. **Only proceed on an explicit A or B.** Do NOT auto-commit. A reply that is neither A nor B is further conversation, not consent.

8. **Log It, then Execute Commit**
   Only after user picks A or B. When the log lives in this repository, first confirm that the index still holds the reviewed diff — the fingerprint of step 3 is unchanged; if it is not, go back to step 3, nothing has been written. Then FIRST append the `[commit]` entry to the resolved area's log with the time-source script — it owns the timestamp and the file choice (see the `/log` skill's Time Source section). Write the subject to a temp file with your file-writing tool (not a shell `echo` — quoting mangles subjects containing quotes or `$VARS`), and the body too when it is not pure ASCII:

   ```bash
   python "{{env:WORKSPACE}}/scripts/area.py" log-append --type commit --title-file <subject-file> <<'EOF'
   - **Did:** <what changed / why>
   - **Tags:** #commit
   EOF
   ```

   Windows PowerShell 5.1 re-encodes non-ASCII piped to stdin as `?` — there, pass the body via `--body-file` as well. The title must equal the commit subject verbatim: `log-check` matches on it. **Fail-closed:** if `log-append` exits non-zero, do NOT commit — fix the reported error first (`git pull` the workspace repo when it says the script is missing; resolve conflict markers in the day's log by keeping both entries, ordered by time, then retry). On success, `git add` the file named in the script's output line — the one path allowed into the index after step 4. Check it like any other file: the classifier must list it as `docs`, print the lane of step 4, and the paths it lists must equal the paths reviewed in step 4 plus the log file — no other path may be added; and that `git add` must be the only change it made to the index — the fingerprint taken with the log file left out, `git -c core.quotePath=true diff --cached --raw --no-abbrev --no-renames -- . ':(exclude)<log file>' | git hash-object --stdin` from the repository root, is the same just before and just after it. A check that fails here leaves the entry in the log: stop and report it, and do not append a second entry. Then `git commit` — the entry travels inside the same commit, so the tree ends clean with no post-commit tail. This is the only log entry for this work — do not also write a `[session]` summary covering the same work.

   After the commit succeeds, run `python "{{env:WORKSPACE}}/scripts/area.py" log-check --commit HEAD` (pass the same `--area`/`--path` used for the entry, if any); a non-zero exit means the entry's timestamp is suspect — surface it in the closing message.

   - **No commit ids in log entries.** The entry is written before the commit exists; describe what and why — the id is recoverable from `git log`.
   - **Log-only commits skip the entry** — and skip `log-check`. If the staged changes are only log files, just commit them: the entries being committed already describe that work, and a new entry would recreate the tail.
   - **Log lives in another repo.** When the work repo ≠ the log repo, the entry cannot travel in the commit, so nothing is staged here: before `git commit`, confirm that the fingerprint of step 3 is unchanged. Commit first, then append the entry, then run `log-check --commit HEAD` in the work repo — the entry stays uncommitted in the log repo until that repo's next commit, which (per the previous bullet) generates no follow-up.

9. **Push (B only)**
   If user picked B, run `git push` immediately after the commit — consent was given at step 7, do not re-ask
