---
model-invocable: false
description: Initiate interview-style planning workflow for complex work
allowed-tools: Agent, Read, Write, Glob
---

Explicitly initiate clarification and planning workflow. Use when starting complex work or when you want structured requirement gathering before implementation.

Usage: /user:plan-work [optional: brief description of work]

## Purpose

This command provides **explicit** planning initiation. The always-on collaboration
contract in `{{ref:principles/memory/refusal-protocol.md}}` governs understanding and advice
in ordinary work too; `/user:plan-work` gives that discussion a durable spec.

**Use when:**
- Starting work you know is complex
- You want structured requirement gathering
- Skipping automatic detection and going straight to planning
- A bounded task still has choices that would benefit from a written agreement

**Relationship to SCOPE CHECK:**
- SCOPE CHECK chooses whether direct work or delegation adds value; it does not determine whether a question matters.
- `/user:plan-work` is an explicit request to clarify and document the work, not authorization to implement it.
- Both use the same understanding criteria; ordinary work does not automatically need a spec.

## Process

### 1. Acknowledge Planning Initiation

If $ARGUMENTS provided, acknowledge the topic and summarize what is already known.
Read relevant available context before asking the user to repeat it.

If no arguments:
> "Starting planning workflow. What work would you like to plan?"

### 2. Clarifying Questions

Ask only the questions that would change the decision or the next step. The categories below
map onto the spec's sections — use them to locate what is still unknown, not as a
questionnaire to complete:

| Category | Feeds into | Key question |
|----------|-----------|--------------|
| **Objective** | Expected Outcome | What does success look like, measurably? |
| **Value** | Expected Outcome | What benefit matters on the user's time horizon, including learning or exploration? |
| **Scope** | Scope and Constraints | What is in bounds, what is out, what bounds the work? |
| **Alternatives** | Alternatives Considered | What else could do it, and what rules it out? One rejected option minimum — the review gate checks it. |
| **Open items** | Open Items | What is unresolved, and which work waits for it? |

Stop when a question would not change the spec: an exchange that replays what is already
agreed is noise, and existing context can fill a section without being asked for.

### 3. Track Convergence

Use `{{ref:principles/memory/subagents.md}}` "Convergence Model": proceed when the outcome,
relevant constraints, main path, and next step are understood, with no unresolved material
gap blocking that step. Existing context can establish this without another exchange.
If clarity is still missing, propose investigation, narrowing the problem, or deferring;
do not advance because a number of exchanges has elapsed.

### 4. Create Spec File

Create or update the spec as meaningful context and decisions emerge, using the canonical
template. Record unresolved questions explicitly and finalize the shared understanding
when ready; do not re-derive the structure here:

**Location:** `specs/[descriptive-name].md` (kebab-case, per `{{ref:principles/memory/planning-artifacts.md}}`)
**Template:** `{{ref:templates/spec-template.md}}` — initial status `Draft`. Fill Expected
Outcome, Scope and Constraints, and Open Items with the shared understanding, decisions and
material gaps; record at least one rejected alternative — the review gate checks it.

### 5. Report Output

After creating the spec, report:
> "Spec drafted: `[path]`
>
> **Acceptance evidence:** [what the Expected Outcome table's verification sources are, or
> 'criteria stated, nothing verified yet']
> **Open items:** [how many, and which of them block work]
> **Next authorization:** the spec moves to Review when you confirm the objective and scope;
> plan creation waits for Approved"

## Example Exchange

**User:** /user:plan-work add a Codex agent to the harness

**Claude:** Starting planning workflow for: add a Codex agent to the harness.

The repo already renders for claude / opencode / codex / dsh, so let me pin down what "add an
agent" means here:
1. Is this a new adapter for a runtime not covered yet — which one, and what is its config root
   and instruction-file format?
2. Should it deploy to every machine, or is this an exploration on one device first?

**User:** A fifth runtime, one device first. Flat AGENTS.md entry, commands under its own
namespace, and it should reuse the existing renderer.

**Claude:** Then the questions that change the plan:
1. Does the runtime load `commands/` at all, and can the model start them — or are they user-only
   like on Codex CLI today?
2. What is the model-selection mechanism, so `model-invocable` maps onto something real?

**User:** Commands are TUI-only for now. Model selection: one pinned model per profile, no tiers.

**Claude:** Confirming the shape before I write the spec:

**Objective:** A fifth adapter renders the canonical content for the new runtime on one device
**Scope:** New `adapters/<id>/adapter.yaml` + renderer projection rules; no canonical content changes
**Constraint:** Commands deploy as user-invocable; `model-invocable` is dropped with a recorded reason
**Verification:** `build` + `doctor` + `pytest` green, then a fake-home deploy dry run

[Creates spec, reports path]
