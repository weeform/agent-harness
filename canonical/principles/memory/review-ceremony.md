# Review Ceremony

On-demand detail for running a review or a spec/plan approval. The always-on gate —
significance criteria, skip-review conditions, no completion without review evidence —
lives in `{{ref:principles/memory/quality-assurance.md}}`.

## Four Review Objects

Each has its own evidence, and approval of one is never evidence for another:

| Review | What is judged | Evidence lives in |
|--------|----------------|-------------------|
| Spec review | Goals and requirements | Spec header |
| Plan review | Implementation path and risks | Plan header |
| Implementation review | The actual change | Commit message or conversation |
| Verification | Run results and acceptance evidence | Commit message or conversation |

An approved plan is an input to the implementation review, not its evidence: the reviewer
checks the diff against the objective *and* the plan, and reports every deviation from the
plan as a finding. A plan header that reads Approved says nothing about whether the code
follows it.

What happens to a deviation depends on its size. One inside the agreed scope is resolved by
recording it — in the commit body, or as a note on the plan — and needs no new approval. One
that changes the goal, the main path, the scope, or a committed cost or risk goes back to the
user (`{{ref:principles/memory/refusal-protocol.md}}`).

## Reviewer Selection

| Change Type | Reviewer(s) |
|-------------|-------------|
| Bug fix, small feature | Engineer (fresh instance) |
| New feature implementation | Architect |
| New component / API change | Engineer + Architect |
| Investigation / MCP tools | Researcher (+ Engineer if code-heavy) |
| Process / workflow changes | PM |
| Cross-cutting changes | Engineer + Architect + PM |

Default reviewer: Architect.

## Review Evidence & Workflow

Evidence line format:
**Status:** [Verdict] by [Role] on [Date]
**Context:** fresh | inherited | unknown — for an implementation review: `fresh` if the reviewer's context holds neither the parent conversation nor the reasoning behind the change, `inherited` if it holds either (a fork of the session, or stored notes), `unknown` if it cannot tell (`{{ref:principles/memory/subagents.md}}` "Context Passing to Subagents")

Verdicts: Approved | Approved with changes | Rejected

Rules:
- a spec's or plan's evidence lives in its file header; an implementation review's evidence
  lives in the commit message or the conversation
- an approved spec or plan is an input to the implementation review, never a substitute for it
- no completion without review evidence
- `inherited` does not satisfy the review gate: spawn a reviewer that starts clean. `unknown` is
  recorded and counts
- user override is the only exception (quote their words, or the criterion that let it through)
- when reviewers disagree, stricter verdict wins until resolved

## Reviewer Spawn Template

Use {{ref:templates/reviewer-spawn-template.md}} as the only spawn template source.
Context passing requirements live in {{ref:principles/memory/subagents.md}} ("Context Passing to Subagents").

## Planning Workflow

Plan format lives in {{ref:principles/memory/planning-artifacts.md}}.
For underspecified work, apply {{ref:principles/memory/subagents.md}} "Clarification Trigger".

### Plan Approval (required before implementation)

| Artifact | Primary Reviewer | Secondary (pick one) |
|----------|------------------|----------------------|
| **Spec** | Engineer | Architect OR Researcher |
| **Plan** | PM | Architect OR Researcher |

Spec/plan review must check Alternatives Considered.
A rejection must cite concrete constraints or evidence.

## Verification Evidence Format

- Build: PASS/FAIL - [command]
- Tests: X/Y passing - [command]
- Functional: [what was tested] - [results]
- Blockers: [reason if verification is partial]

Retry budget and escalation format: `{{ref:principles/memory/error-recovery.md}}` "Fix Attempt Budget".
