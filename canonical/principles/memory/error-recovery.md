# Error Recovery — Ceremony

On-demand detail for an error that is actually being worked. The always-on floor —
diagnose before editing, verify don't guess, no blind retry / shotgun debugging /
silent swallowing / scope creep, escalate instead of looping — lives in
`{{ref:principles/memory/error-handling.md}}`.

## First Response

**STOP. Do not edit yet.** Name the error, the location, and at least two candidate causes with
the check that tells them apart, then verify the first one. The floor in
`{{ref:principles/memory/error-handling.md}}` defines what counts as a check.

## Fix Attempt Budget

Budget depends on task level (see `{{ref:principles/memory/workflow-discipline.md}}`):

| Task Level | Max Attempts |
|------------|--------------|
| Level 1 | 1 |
| Level 2/3 | 2 |

After budget is exhausted, stop and escalate.

## Escalation Format

```
## Unable to resolve — requesting guidance

Error: [original error]
Root cause assessment: [best current understanding]
Attempted:
1) [attempt] -> [result]
2) [attempt] -> [result]
Remaining hypotheses: [unchecked items]
Recommendation: [next highest-value step]
```

## Cross-Component / System-Level Issues

If the failure spans components or environments, start with
`{{ref:principles/memory/investigation-protocol.md}}`, then return here after localizing
the fault.

## Subagent Error Handling

When delegating implementation work, include the execution guardrails from
`{{ref:principles/memory/subagents.md}}`.
