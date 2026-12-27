# Reviewer Spawn Template

Copy into every reviewer spawn prompt (full context requirements: `{{ref:principles/memory/subagents.md}}` "Context Passing to Subagents"). Do not improvise the structure.

```text
Role: Reviewer — [role] per review-ceremony.md "Reviewer Selection"

What to review:
[artifact: spec/plan paths, or changed files / diff for an implementation review]
[implementation review of plan-based work: also name the approved plan — the diff is checked
against objective and plan, and a deviation from the plan is a finding]

Original objective (verbatim):
[copy the user request or spec objective — the review checks against this, not surface quality]

Review focus:
[what matters for this change type: correctness, spec match, security, maintainability, reversibility ...]

Constraints — read-only review:
- Do NOT create, modify, delete or move any file inside the repository; report findings, never fix them.
- No git write operations (add / commit / stash / checkout / restore / reset / clean / apply).
- Scratch output goes only to [scratch directory: one per reviewer, assigned by the coordinator], never into the repository.
- Run only the commands listed here: [allowed commands, e.g. specific test invocations; or "none"].

Verdict rules:
1. Check the artifact against the ORIGINAL objective — approval must state "This achieves [goal] because [reasoning]"; without goal-anchored reasoning, sign-off is hollow.
2. Report findings by severity, each with file:line reference.
3. For a spec or plan: verify "Alternatives Considered" names a real rejected option with a
   constraint or evidence reason. "Not as good" is not a reason — send it back.
4. For an implementation review, state whether your context holds the parent conversation or the
   reasoning behind this change — from a fork of the session or from stored notes — or that you
   cannot tell. Instructions and memory entries that carry neither do not count. The review
   evidence records it.
5. End with: Approved | Approved with changes | Rejected — one-line justification.
```

Read-only review task: Execution Guardrails optional (per `{{ref:principles/memory/subagents.md}}`).

Read-only is a prompt constraint, not a tool restriction: the reviewer agents carry Write / Edit / Bash. Keep the Constraints block in every reviewer prompt and give each reviewer its own scratch directory. After hand-back, compare `git status` and the reviewed paths with the pre-review snapshot before trusting the verdict.
