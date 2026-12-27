# Workflow Discipline

Apply to tasks that change code, config, or docs. Read-only queries are exempt.
Use project-local workflow rules when present. Collaboration and decision boundaries
are owned by `{{ref:principles/memory/refusal-protocol.md}}`.

## Task Classification

Classify before starting change work. Levels determine the depth of preparation and
verification; they do not create a new user-approval gate at every step.

### Core Concept: Review Points

A **review point** is an independent correctness question, not a required user
confirmation. One parameter change propagated identically across many callers is one
review point; new routing, validation, and error handling may be separate points.
Use risk and logical boundaries rather than file or line count alone.

### Classification Rules

| Task | Level |
| ---- | ----- |
| Mechanical changes or one simple review point | Level 1 |
| One complex review point or 2–3 review points | Level 2 |
| Architecture/design decisions, significant unknowns, or 4+ review points | Level 3 |

Escalate when public interfaces, control flow, cross-module boundaries, or the size of a
logic change introduce additional risk. If safety or scope is uncertain, use the higher
level until evidence resolves it. Small-looking code changes can still have a large impact.

### Level Definitions

**Level 1 — Direct Execution**

Mechanical work or one simple correctness question. Understand the request, execute,
verify, and report the result. No separate design or plan is needed unless project rules
require one. Clear authorization and sufficient context need no playback exchange.

**Level 2 — Design+Plan Combined**

Several correctness questions or a complex one. Combine the design and task breakdown
in one proportional artifact. Resolve material choices, obtain required plan review,
then execute in coherent, verifiable steps within the authorized scope.

**Level 3 — Design and Plan**

Architecture decisions, substantial uncertainty, or many independent correctness
questions. Establish the design and then the execution plan, using separate artifacts
when the decisions need separate treatment. Resolve the goal and major approach with the
user and obtain required spec/plan review before implementation. Existing approved
artifacts and decisions remain valid; do not ask for the same approval again.

Levels govern execution depth only. Independent quality review and git consent remain
mandatory under their own rules, including for Level 1 behavior changes. Error-handling
fix-attempt budgets continue to use Level 1/2/3.

## Phase Definitions

### Phase 1: Understand

Use existing conversation, governing artifacts, and accessible facts to understand the
intended outcome, relevant constraints, main path, and acceptance criteria — per the
collaboration contract in `{{ref:principles/memory/refusal-protocol.md}}` "Understand What
Matters" (the single source for clarification and readiness). Apply the premise check from
`{{ref:principles/entry.md}}` "Task Classification Gate". Exit when context is sufficient
for the next action and critical unknowns are resolved.

### Phase 2: Design

For Level 2, combine with Phase 3. For Level 3, give design decisions their own treatment.

Describe the outcome, affected components, relevant constraints, and significant tradeoffs.
Consider plausible alternatives, including reuse or a smaller experiment where useful;
explain the rejected option or what rules out alternatives. Do not invent alternatives
just to fill a template.

Exit when the main approach is within the user's authorization and required spec review
has passed. A new goal, main path, or material commitment needs the user's decision;
routine implementation choices within an agreed approach do not.

### Phase 3: Plan

Break the agreed approach into coherent, independently verifiable tasks. Keep mechanical
propagation together and order dependencies so a task can be checked when completed.
Use the artifact conventions in `{{ref:principles/memory/planning-artifacts.md}}`.

Exit when the plan fits the authorized approach and has required review approval under
`{{ref:principles/memory/quality-assurance.md}}`. Bring material scope, cost, or approach
changes to the user; do not request separate reapproval of already authorized breakdowns.

### Phase 4: Execute

Work in logical steps and verify the results. Capture baseline checks before edits and
compare equivalent or stronger checks afterward, as required by quality assurance.
Routine implementation and revisions inside the agreed scope proceed autonomously.

Communicate useful progress and material findings promptly. Before changing the agreed
commitment, explain the finding, impact, recommendation, and decision needed. Wait only
on dependent work or an applicable authorization gate, not after every edit or test.
Keep mechanical propagation labeled as a shared pattern so review can focus on the core
change.

### Change Brief Format

Use a concise Change Brief at meaningful checkpoints and completion. It helps the user
navigate the diff; it is not a request to approve each implementation step.

- State the outcome and why it matters.
- Link affected files and identify the core methods or sections when useful.
- Group identical propagation by pattern; avoid duplicating the diff.
- Report verification, remaining uncertainty, and any decision the user actually needs to make.

For mechanical changes, a summary, affected files, and verification are enough.
For behavior changes, explain the reasoning and impact as well. Commit preparation and
consent follow the git protocol separately.

## Rollback

| Discovery | Action |
| --------- | ------ |
| A task needs more work within the agreed approach | Update the remaining breakdown; communicate material effort changes. |
| New evidence invalidates the approach | Preserve completed work; explain the evidence and impact, return to Design, and resolve the main-path decision with the user. |
| Requirements were misunderstood | Acknowledge the correction, pause affected work, and return to Understand. |
| User says "stop" / "wait" | Halt operations and await instruction. |

Do not discard work or perform destructive rollback without the authorization required
by `{{ref:principles/memory/security.md}}`.

## Relationship to Other Systems

- **SCOPE CHECK** in `{{ref:principles/memory/session-protocol.md}}` decides whether direct work
  or **DELEGATE** is more useful, based on independent judgment, separability, context,
  and coordination cost. It is independent of Level classification.
- Level classification applies to the work whether performed directly or delegated.
  Pass the applicable level, constraints, and execution guardrails to implementers.
- **Quality assurance** owns independent spec/plan review before implementation and
  significant-change review before commit. This workflow does not replace those gates.
- **Git conventions** own commit and push consent. Completing an execution step does not
  authorize a commit, and does not require a commit prompt.
- **Collaboration** owns clarification, advice, and decisions about changed goals or
  main paths. More automation of routine steps must not mean less communication about
  what matters.

## Anti-Patterns

- Starting dependent work before understanding the goal or resolving critical unknowns.
- Inflating or lowering the classification to manipulate ceremony.
- Treating a reviewer recommendation as user consent to change the main path.
- Asking for repeated confirmation of an already authorized action.
- Continuing silently when new evidence changes the user's decision basis.
- Committing without the git consent gate.
