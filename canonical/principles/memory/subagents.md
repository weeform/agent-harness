# Subagent Philosophy

The four specialist subagents (Engineer, PM, Researcher, Architect) operate as a **virtual feature crew**, providing richer analysis and diverse perspectives on complex work.

## SCOPE CHECK

The decide-to-delegate rule is always-on in `{{ref:principles/memory/session-protocol.md}}`
"SCOPE CHECK". Everything below is what happens after that decision.

### Clarification Trigger

Follow `{{ref:principles/memory/refusal-protocol.md}}` before delegation or execution.
Clarification is needed when an unresolved question materially affects the goal,
constraints, scope, main path, cost, or risk. First check accessible facts. Task duration
does not decide whether ambiguity matters. Sufficient existing context needs no extra
exchange; pause only work dependent on a material unresolved answer.

### Convergence Model

Readiness means the intended outcome, relevant constraints, main path, and acceptance
criteria are understood well enough to act, with critical unknowns resolved. Record
decisions and remaining gaps in the spec when one exists. Noncritical, reversible
implementation assumptions can be stated and checked during work; they must not replace
a missing decision about the goal or main path.

There is no minimum or maximum exchange count. If discussion stalls, identify the missing
evidence or decision and suggest how to obtain it. A ready signal does not supply a missing
critical fact; an already complete request needs no ritual playback.

## Orchestrator Responsibilities

The main session may implement cohesive work as well as coordinate. When delegating, it
owns the shared understanding, supplies context, manages dependencies and review, and
synthesizes results. Parallelize independent tasks; give dependent tasks their predecessor's
verified output. Surface disagreements that affect the user's decisions rather than
silently choosing a different goal or main path.

## The Virtual Feature Crew

These roles guide task delegation. Required review assignments come from
`{{ref:principles/memory/review-ceremony.md}}` "Reviewer Selection".

| Role | Useful contribution |
| ---- | ------------------- |
| **Architect** | System design, tradeoffs, alternative approaches |
| **Engineer** | Implementation, code review, debugging |
| **Researcher** | Investigation, evidence gathering, codebase exploration |
| **PM** | Outcomes, planning, scope assessment, progress tracking |

Use multiple agents when their independent perspectives or separable work justify the
coordination cost. A complex task does not automatically need every role.

## Invocation Methods

**Natural language (recommended):**

- "Have the researcher investigate..."
- "Get the architect's take on this design"
- "Spawn engineer and architect in parallel to review"

**Explicit command:**

- `/user:consult [persona]` for quick consultation

**Direct spawn tool:**

Commands are written in Claude Code's form: where one says "spawn with `subagent_type: <role>`" or shows an `Agent(...)` call, invoke the role the way your own agent's block below says — the role is the same.

<!-- agent:claude -->
- Use the `Agent` tool with `subagent_type: architect|engineer|pm|researcher`- Best for longer delegated work with specific deliverables
<!-- /agent -->

<!-- agent:opencode -->
- Use the `subagent` tool with `agent: <id>` (architect / engineer / pm / researcher)- Best for longer delegated work with specific deliverables
<!-- /agent -->

<!-- agent:codex -->
- Codex runs a subagent only when the user explicitly asks — directly, or through a command the user started, such as `/user:consult` where this agent offers it to the user — and the request names the custom agent (architect / engineer / pm / researcher, TOML files under `~/.codex/agents/`; there is no `subagent_type`). A delegation you decided on yourself is not that ask: get the user's request first, then run the named agent — "Have the engineer agent review …" — and wait for its result; never report a run that did not happen.- Best for longer delegated work with specific deliverables
<!-- /agent -->

<!-- agent:dsh -->
- Use the `subagent` tool with `description`, `prompt`, and optional `name` / `cwd`. DSH has no `subagent_type`: the role comes from the prompt.
- Open the prompt with `Call skill({ name: 'role-<id>' }) and follow it.` so the child loads its role card (architect / engineer / pm / researcher) instead of receiving a pasted copy.- Best for longer delegated work with specific deliverables
<!-- /agent -->

### Model Selection

**Single source:** never pass `model:` on spawn calls, and never hardcode a model ("always
opus" / "never Sonnet/Haiku") in spawn prompts or command text — the agent definition's
frontmatter and the backend model mapping decide. On backends where several tiers map to one
model the pin is a no-op anyway. Documented exception: workflow-local automations may pin a
lighter model for short reconciler/cleanup subtasks.

## Context Passing to Subagents

**Pass what a subagent needs; do not assume what it was given.** Three things are separate, and a runtime can provide one without the others:

- **Independent reviewer** — it did not write the implementation it is judging.
- **Fresh context** — it does not carry the reasoning and the conclusions of that implementation.
- **Explicit context contract** — it receives the objective, the constraints and the material.

The first is a choice: delegate to someone who did not do the work. The third is yours in every case, and the table below is what it requires. The second is a condition of the runtime, to be established rather than assumed: a subagent may start blank, with no parent conversation and no knowledge of its own, but a runtime may load project instructions for it, or fork the parent session — and a fork carries everything, conclusions included. Work that must be judged independently is never handed to a fork of the session that did it. For an implementation review, the reviewer states whether its context holds the parent conversation or the reasoning behind the change — from a fork of the session or from stored notes — or that it cannot tell. The evidence records the answer as `fresh` (neither), `inherited` (either) or `unknown`. Other standing context does not count — the project's own instructions, a user-level configuration: it is not the work's reasoning. `inherited` does not satisfy the review gate: spawn a reviewer that starts clean. `unknown` is recorded and counts.

### Required Context Elements

Every subagent delegation MUST include these context elements:

| Element | Required | Description |
| ------- | -------- | ----------- |
| **Active spec reference** | Yes (when spec exists) | Path to governing spec: `specs/[name].md` |
| **Original objective** | Yes | Copied verbatim from spec or user request--not a reference |
| **Execution guardrails** | Yes (for implementation tasks) | Behavioral constraints to prevent subagent drift (see below) |
| **Task-specific context** | As needed | Supporting material relevant to the specific task |

**Why copy objective, not reference?** A subagent sees the orchestrator's context only through the spawn prompt — and the one case where it sees more, a fork, is the case that must not judge the work. A path reference requires the subagent to read the file; a copied objective is immediately available. The objective anchors all subagent work to the original goal.

**When to reference instead: agent-definition files.** The copy rule applies to spawn prompts (one-shot, anchoring an ephemeral task). Inside long-lived agent definition files (`agents/*.md`, `skills/*/SKILL.md`), pointing to a stable on-disk file should use a **resolvable path reference** ("read the referenced memory module and follow it"), never an inline copy of the target's content — every copy is a sync obligation, and copies demonstrably drift. Self-containment applies only to what the subagent cannot obtain (role identity, spawn context); a readable file is one `Read` away. Exception: continuously-needed generic mechanics (e.g. context-budget awareness) stay inline, marked with `<!-- shared-section: ... (keep in sync) -->`.

### Execution Guardrails for Subagents

**Unified spawn template** — single source. Copy into every Engineer implementation task prompt:

1. One logical change at a time — do not bundle independent logic changes
2. Mechanical propagation can be batched — list files and pattern
3. Stop if scope expands — return analysis to coordinator
4. Do not make unrequested changes — no "while I'm here" improvements
5. Report uncertainty — say so explicitly rather than guessing
6. Change Brief after each step — one line per file, method + what changed + why

**Error-handling addendum** (from `{{ref:principles/memory/error-handling.md}}`):

> Error handling: If you encounter an error, analyze it before attempting a fix. Do not retry blindly. Once your fix-attempt budget is exhausted (1 for mechanical tasks, 2 for logic changes — {{ref:principles/memory/error-recovery.md}}), stop and return your full analysis to the coordinator. Include: error, hypotheses tested, results, and remaining unknowns.

**No-guessing-values addendum** (from `{{ref:principles/memory/knowledge-boundary.md}}`):

> If you need project-specific values (URLs, env vars, config keys, flag names) that are not provided in this prompt, STOP and ask the coordinator. Do not guess or use placeholder values that look real.

**When to include:** Always for Engineer implementation tasks. Optional for Researcher (read-only) or PM (planning-only) tasks.

### Context Checklist (Pre-Delegation)

Before spawning, verify:

```text
[ ] Spec reference: specs/[name].md (or "No active spec")
[ ] Original objective: [copied text]
[ ] Execution guardrails: [included / omitted because read-only task]
[ ] Override: [if any element missing, state reason]
```

**Delegation blocked if:** Required element missing AND no override logged.

### Context Override Mechanism

**When to override:** Some delegations legitimately don't need full context (e.g., exploratory research before spec exists, utility tasks unrelated to codebase). Include in spawn prompt: `**Context override:** [element] omitted because [reason]`.

## Preference Consumption

Before making judgment calls, check stored user preferences on the topic and align with the user's established patterns. Lightweight check, not a blocking step — skip if no results or not relevant.

| Moment | Recall query | What it informs |
|--------|-------------|-----------------|
| Presenting information (todo, dashboard, report) | "user preference {topic}" | What to highlight vs omit, detail level, ordering |
| Writing code or PR descriptions | "user preference code style" or "user preference PR" | Naming, verbosity, structure, comment density |
| Composing messages (Slack, PR comments) | "user preference communication" | Tone, formality, level of detail per audience |
| Choosing approach (delegate vs direct, plan vs jump in) | "user preference workflow" | Whether to ask or proceed, ceremony level |
| Offering suggestions or pushback | "user preference suggestions" | When to volunteer ideas vs wait to be asked |
| Explaining or teaching | "user preference explanation" | Depth, analogies, skip-what-they-know |

**Rules:**
- Preferences are soft guidance, not hard rules — apply judgment on fit to the current context
- If a preference seems outdated or contradicted by current behavior, update it rather than blindly following

How to apply them (silently; recent overrides older): `{{ref:principles/memory/session-protocol.md}}` "General".

## Context-Aware Delegation

Delegate bounded detail when retaining it would obscure the user's goal, decisions, or
unresolved questions. Keep enough context to evaluate the result and explain its impact.
If the main session can no longer maintain a reliable shared understanding, prepare a
handoff; delegation is not a substitute for recovering missing context.

## Review Loop for Drafted Artifacts

Draft against the governing spec or request, obtain the review the gate requires
(`{{ref:principles/memory/review-ceremony.md}}` "Plan Approval", "Review Evidence & Workflow"),
resolve findings within the agreed scope, and retain the approval evidence.

- Routine revisions within the authorized scope proceed autonomously.
- A reviewer may identify a better approach but cannot authorize a new goal, main path, or
  material commitment on the user's behalf — that follows `{{ref:principles/memory/refusal-protocol.md}}`.
- For delegated revisions, pass the current artifact, the findings, the original objective, and
  the governing spec or plan.
- Approval must explain why the artifact meets the intended outcome, not just that the latest
  edits look acceptable. If revisions expose missing knowledge, investigate or clarify instead
  of cycling blindly.

## Reviewed Handoffs

Handoffs at major milestones preserve progress and enable fresh-context continuation. **Not all handoffs need review** — distinguish by significance:

| Handoff Type | Criteria | Review Required |
|-------------|----------|-----------------|
| **Major** | Plan/phase completed; complex multi-session work; context > 70% with significant in-flight state | Yes — PM + Researcher in parallel |
| **Simple** | Natural pause; end of day; single-task session; no complex in-flight state | No — update SESSION-BOOTSTRAP.md per `{{ref:principles/memory/session-protocol.md}}` |

**Major handoff process:**

1. Draft SESSION-BOOTSTRAP.md update
2. Spawn **PM** and **Researcher** in parallel to review:
   - PM: Is the framing clear? Are next steps actionable? Any scope drift?
   - Researcher: Is context sufficient? Any missing information for resumption?
3. Incorporate feedback
4. Finalize handoff

**When in doubt:** If the next session would struggle to resume without perfect framing, treat as major.

## Review Before Commit

The gate is always-on in `{{ref:principles/memory/quality-assurance.md}}`; reviewer assignment
in `{{ref:principles/memory/review-ceremony.md}}` "Reviewer Selection". Key principle:
**cross-role review** — the reviewer brings a different perspective than the executor.
