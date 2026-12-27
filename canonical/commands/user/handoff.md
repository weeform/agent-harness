---
model-invocable: false
description: Close a session by writing verified state, the resume entry, and open risks into SESSION-BOOTSTRAP.md
allowed-tools: Read, Write, Edit, Bash, Agent
---

Close the session: leave the next one a file it can resume from, not a memory it has to
reconstruct.

Usage: /user:handoff

## Process

1. **Find the task and its evidence**
   Locate the active SESSION-BOOTSTRAP.md — the resolved area's `projects/*/` (resolve the
   projects area with `python "{{env:WORKSPACE}}/scripts/area.py" path projects`, per
   project-conventions). If several are active, ask which to close. Read it before writing: the
   session's work is measured against what that file declared.

2. **Write what is now verified**
   Update Current State with what this session actually established: checks that passed,
   findings confirmed, decisions recorded (significant ones also go to DECISIONS.md). What the
   next session would otherwise have to re-derive is exactly what to write down. Add the paths
   touched this session to Key Files.

3. **Write the resume entry**
   Next Actions carries the one action a cold session starts with, with its input paths. Not
   the queue of everything left — the entry point first, the rest behind it.

4. **Write the remaining risk**
   Anything in flight a fresh session could trip on: a stale build, a failed check nobody has
   diagnosed, an assumption this session made but did not confirm. State it where the next
   session reads first. An unrecorded risk is a planted trap.

5. **Append the handoff note**
   One timestamped block under Handoff Notes:

   ```markdown
   ### Handoff: [timestamp]
   **Verified this session:** [what is now established, with the check that proved it]
   **Resume at:** [file or action the next session starts with]
   **Open risk:** [what could bite, and where its evidence lives]
   ```

6. **Review major handoffs**
   Per `{{ref:principles/memory/subagents.md}}` "Reviewed Handoffs": a major handoff — plan or
   phase completed, multi-session work, or large in-flight state — is read by **PM** and
   **Researcher** before the session ends. PM: is the framing clear and the next step
   actionable, are plan files in sync. Researcher: is anything needed for resumption missing.
   A routine pause does not get a review.

7. **Log it**
   Append one `[session]` entry per the `/log` skill, grouping the session's work by topic and
   carrying `Remaining:` for unfinished items. This is the entry that survives when work ends
   without a commit.
