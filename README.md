# agent-harness

[![CI](https://github.com/weeform/agent-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/weeform/agent-harness/actions/workflows/ci.yml)

English | [中文版](README.zh-CN.md)

**A cross-agent framework for context engineering, behavioral governance and workflow
orchestration.**

A personal agent harness, in daily use and still evolving, published as a worked example: how
layered instructions, context management, workflow constraints, cross-agent adaptation and
automated verification bring a coding agent into a governable engineering process. The README is
written to show the reasoning behind the rules, not only the rules.

The engineering implementation behind that design is one source of truth for the rules, skills,
commands and role agents that steer coding agents — written once, checked by the build, and
rendered for four of them on a machine: **Claude Code, OpenCode, Codex CLI and DeepSeek Harness**.
What is verified live on each is recorded in §7.

`canonical/` holds the content, `adapters/` hold what differs per agent, and `bin/harness`
renders, checks and deploys it. The system as it is is described in
[ARCHITECTURE.md](ARCHITECTURE.md) (Chinese translation in
[ARCHITECTURE.zh-CN.md](ARCHITECTURE.zh-CN.md)); [DESIGN.md](DESIGN.md) (Chinese, English
translation in [DESIGN.en.md](DESIGN.en.md)) is the historical design record of the first engine.

## Architecture at a Glance

The three pillars of §1 and the engine that carries them, in one picture:

```text
                      Human intent
                            │
                  Behavioral governance
         Authorization · Review gate · Evidence
                            │
                   Context engineering
          Always-on · On-demand · Task context
                            │
                 Workflow orchestration
           Plan · Delegate · Review · Hand off
                            │
                  Configuration engine
             Parse · Check · Render · Deploy
                            │
         ┌─────────────┬────┴────────┬────────────────┐
         ▼             ▼             ▼                ▼
    Claude Code    OpenCode      Codex CLI     DeepSeek Harness
```

The three middle layers are the pillars, read in any order; each is written once in `canonical/`
and projected by the engine onto four agents. Three cases carry the reasoning in full:

- [Commit review gate](#51-commit-review-gate) — a decision that can be read off its inputs is made
  by a script, so the same diff always gets the same answer.
- [Advisory collaboration](#52-advisory-collaboration) — the agent advises and the user decides:
  how to disagree, when to ask, and when to stop asking.
- [DeepSeek Harness adaptation](#53-deepseek-harness-adaptation) — one body of content on an agent
  shaped differently: what was kept, what could not be, and what is still unverified.

## 1. What is this?

**Three pillars, and the implementation that carries them.** The repo answers four questions.
Each is engineered on its own, and each is worth reading for itself:

| | The question it answers | Where it lives |
|---|---|---|
| **Context engineering** | What is the agent told, when, and what is held back until it is needed | `manifest.yaml` load order, `canonical/principles/entry.md`, the Tier-1 / Tier-2 memory split, skills (§3.1, §4.1) |
| **Behavioral governance** | What may the agent decide alone, what must it ask first, and what must it never do | Always-on memory modules: confirmation gates, the collaboration contract, review lanes, declared confidence (§3.2–3.4, §4.2) |
| **Workflow orchestration** | How a task, a delegation and the state that outlives a session are carried through | `workflow-discipline.md`, `subagents.md`, `session-protocol.md`, `canonical/agents/`, the `/log` and `/todo` skills (§4.2–§4.4) |
| **The engineering implementation** | How one body of content reaches four agents with different formats, verifiably | `adapters/`, `bin/harness`, `tests/` (§6); described in [ARCHITECTURE.md](ARCHITECTURE.md) |

Nothing has to be deployed to read it: §8 says where to start for a given question. The design
principles and the case studies (§3–§5) carry most of the value, and each one names the files to
read.

**What gets deployed.**

| Content | Count | Notes |
|---|---|---|
| Memory modules | 17 | 11 always-on (Tier-1, load order declared in `manifest.yaml`), 6 loaded on demand (Tier-2) |
| Skills | 5 | Protocol and knowledge skills the model loads when a task calls for them |
| Commands | 14 | User-invoked workflows such as `/user:commit`, `/user:handoff`, `/user:consult` |
| Role agents | 4 | `architect`, `engineer`, `pm`, `researcher` |
| Support assets | | Templates (spec, plan, reviewer spawn), scripts |

A build of 2026-12-27 produces 189 files across the four agents.

## 2. Why it was built

The engine and the instructions answer two different needs, and the repository keeps both records.

**The engine: one copy of the rules, and a way to deploy it to a fresh machine.**

Every coding agent keeps its configuration in its own directory and its own format. Maintaining
the same rules for several of them by hand has three failure modes:

- **Copies drift.** A rule fixed for one agent stays wrong for the others.
- **Device values leak.** Home paths, model endpoints and tokens end up inside shared files.
- **Nothing is verifiable.** There is no way to tell whether what an agent actually loads is what
  the repository says, or whether a deploy overwrote something it did not own.

The design record of 2026-09 states the need as six requirements: migrate the configuration of a
named agent; migrate all of them when none is named; agent-independent content — skills,
commands, memory, the working principles, the four role agents — shared by every agent as one
true copy; a tool for managing memory entries (it belonged to the first engine); room to add a
new agent; and a fresh device deployed from this repository alone, quickly and correctly
([DESIGN.md](DESIGN.md) §0).

**The instructions: what a rule file usually leaves out.** A rule file says what to produce. The
designs below start from the questions it says less about, and each one is recorded with its
evidence:

- Always-on text is paid for in every session of every agent (§3.1).
- "Significant changes need a review" is easy to write and hard to apply, because models judge
  significance differently (§3.2, §5.1).
- A review by the agent that wrote the change is not an independent one: significant changes are
  reviewed by an agent that did not write them (§3.3).
- How to *disagree*, when to *ask* and when to stop asking drifts between two failure modes
  (§3.4, §5.2).
- A subagent can be relied on only on what it is given, and whether it starts blank is for its
  runtime to say — so what it is given is spelled out, and its independence is established rather
  than assumed (§3.3, §4.3).
- A session's context is lost when it ends (§3.5, §4.4).
- Agents that accept the same rules do not accept them in the same form, or with the same
  capabilities (§3.6, §5.3, §6).

**What changed along the way.** The first engine — designed from 2026-09, its core completed on
2026-10-27 — deployed by linking each agent's directory into the repository. It was replaced on
2026-11-03 by `bin/harness`, which deploys copies and fingerprints each build. The agent set grew
from Claude Code and OpenCode — a third, WorkBuddy, was investigated and deferred — to include
Codex CLI and DeepSeek Harness. The published history starts at this edition (§7); the first
design record is kept, with a table of what changed since (§10).

## 3. Design Principles

Six principles. Each one states the problem it answers and the rule that answers it; §4 shows the
mechanisms and the flow of a task, and §5 gives three cases in full.

### 3.1 Context is a limited resource

**Problem.** Always-on text is paid for in every session of every agent. The harness keeps that
layer to what the agent needs in order to *decide*, and moves the procedure behind each decision
into files that are loaded on demand.

Tier-1 is 24,378 bytes and Tier-2 is 34,829 bytes (source files, measured 2026-12-27): 59% of the
memory text is loaded only when it is needed.

**A floor and a ceremony.** Three on-demand modules are reached through a pointer. Their
counterpart in the always-on layer states the rule in a sentence and says when to load the rest:

| Always-on floor | On-demand detail | Loaded when |
|---|---|---|
| `error-handling.md`: diagnose before editing, verify don't guess | `error-recovery.md` | an error is actually being worked |
| `quality-assurance.md`: the review lane comes from the staged diff | `review-ceremony.md` | a review or a spec/plan approval is being run |
| `project-conventions.md`: when a spec or a plan is needed | `planning-artifacts.md` | one is actually being written |

The other three are reached through a skill, and the always-on layer points at those too: the
entry's Task Classification Gate loads the `workflow-discipline` skill, `session-protocol.md` names
the `subagent-delegation` route into `subagents.md`, and `error-recovery.md` hands a
cross-component failure to `investigation-protocol.md`.

§4.1 shows the layers this produces and how the same split reaches four agents.

### 3.2 Deterministic decisions belong in code

**Problem.** "Significant changes need a review" is easy to write and hard to apply: *significant*
is then judged by the model, and different models in different contexts judge it differently. This
gate used to count files and lean on doubt, so a five-file log commit looked riskier than a
one-file behaviour change.

The principle: a decision that can be read off its inputs — here, the *kind* of file a staged diff
touches — is made by a script, printed with the class of every file, and pinned by tests, so the
same diff always yields the same answer. What the script cannot judge it does not pretend to:
understanding stays with the model, and authority stays with the user. The gate is walked through
in §5.1. The same move is made on the instruction text itself ("Static checks on instruction
text", in §6).

### 3.3 Independent review needs independent context

"Independent" bundles three things that a runtime can provide separately:

| | The question it answers | What secures it |
|---|---|---|
| Independent reviewer | Did this agent write the implementation? | Who is spawned: an agent that did not |
| Fresh context | Does it carry the reasoning and the conclusions of the work it judges? | The runtime — a clean subagent starts without them; a fork of the session that did the work carries them |
| Explicit context contract | Does it receive the objective, the constraints and the material? | The spawn prompt (§4.3) |

The first and the last are this harness's to secure, and it does. The middle one is not something a
spawn prompt can promise: whether a subagent starts blank, is handed project instructions, or
inherits its parent's context is a property of the agent runtime. So fresh context is treated as a
condition to be established, not a fact to be assumed. Work that must be judged independently is
never handed to a fork of the session that did it. Which kind of reviewer it was is part of the
evidence: in an implementation review, the reviewer states whether its context holds the parent
conversation or the reasoning behind the change, and the evidence records the answer as `fresh`
(neither), `inherited` (either — from a fork of the session or from stored notes) or `unknown` (it
cannot tell). Other standing context — the project's own instructions, a user-level configuration —
does not count: it is not the work's reasoning. `inherited` does not satisfy the review gate;
`unknown` is recorded and counts. The explicit contract is what makes the review possible either
way: everything the reviewer needs is passed to it, whatever else the runtime adds.

Two rules follow:

- **Where does an independent view come from?** Significant changes are reviewed by an agent that
  did not write them. Cross-role by principle: the reviewer brings a different perspective than
  the executor.
- **Who reviews what?** By change type — a bug fix goes to an engineer, a new feature to the
  architect, a new component to both, a cross-cutting change to all three roles.

**Four review objects, four kinds of evidence.** Each has its own evidence, and approval of one is
never evidence for another:

| Review | What is judged | Evidence lives in |
|---|---|---|
| Spec review | Goals and requirements | Spec header |
| Plan review | Implementation path and risks | Plan header |
| Implementation review | The actual change | Commit message or conversation |
| Verification | Run results and acceptance evidence | Commit message or conversation |

An approved plan is an input to the implementation review, not its evidence: the reviewer checks
the diff against the objective *and* the plan, and reports every deviation from the plan as a
finding. A plan header that reads Approved says nothing about whether the code follows it.

**The reviewer template knows what it cannot enforce.** `reviewer-spawn-template.md` is the only
spawn template for reviewers. Its verdict rules tie approval to the original objective — approval
must state "This achieves [goal] because [reasoning]"; without goal-anchored reasoning, sign-off is
hollow — and a spec's "Alternatives Considered" has to name a real rejected option with a reason:
"Not as good" is not a reason. The template then says plainly that its read-only constraints are
"a prompt constraint, not a tool restriction": the reviewer agents carry Write, Edit and Bash. So
the constraints stay in every reviewer prompt, each reviewer gets its own scratch directory, and
after hand-back the coordinator compares `git status` and the reviewed paths with a snapshot taken
before the review, before it trusts the verdict.

**Files.** `canonical/principles/memory/review-ceremony.md` (who reviews what, the evidence
format), `quality-assurance.md` (the always-on gate) and
`canonical/templates/reviewer-spawn-template.md`.

### 3.4 Advice, decisions and authorization

**Problem.** A rule file usually says what to produce. It says less about how to *disagree*, when
to *ask*, and when to stop asking. Left to the model, those answers drift between two failure
modes: an agent that only carries out the request, or one that asks for procedural confirmation at
every step. This harness writes that part down as well, as an always-on contract.

**Files.** `canonical/principles/memory/refusal-protocol.md` (the owner of the contract),
`knowledge-boundary.md`, `user-profile.md`, and `plans/advisory-collaboration.md` — the record of
one full design iteration.

**The contract, question by question.**

| Question | The rule |
|---|---|
| When should the agent question the plan? | When there is a meaningful omission, a hidden maintenance cost, a conflict with an earlier decision, or an alternative with a clear benefit. Give evidence, consequence and recommendation; the choice stays with the user. |
| Investigate, or ask? | Check what can be checked first. Pause only the work that depends on the unknown. Readiness depends on understanding, not on a number of exchanges. |
| The user accepts the trade-off? | Support that choice: do not substitute the preferred alternative and do not repeat the objection — unless significant new evidence changes the trade-off. |
| New evidence mid-task? | State finding → impact → recommendation → decision needed, before the agreed commitment changes. |
| What does the agent actually know? | Three confidence levels — verified, ⚠️ inferred, ❓ unverified — plus a table of the prompts that most often produce a confident fabrication, each with the answer that replaces it. |
| When is no confirmation needed? | Clear, authorized work proceeds without a playback round or a confirmation after each step. |
| What may it "learn" about the user? | Profile content comes from what the user states, never from what the agent infers: propose first, apply after confirmation. |

The line it draws: advice is neither refusal nor permission to substitute a preferred goal. When
the user accepts a trade-off, that choice is supported without the objection being repeated, and a
conflict with an earlier explicit decision needs the user's resolution first. The always-on
boundaries — security and irreversible or externally visible actions, commit and push consent,
independent review — are not advice, and advice never overrides them.

### 3.5 Persistent state lives outside the session

**Problem.** A session's context is lost when it ends, and the harness is the wrong place to keep
it: instructions are shared by every project and published, while working state is personal and
changes daily. This repo therefore holds only the instructions. The state lives in a companion data
repo, the *workspace*, and the two meet through a small set of contracts.

**Files.** `canonical/skills/log/SKILL.md`, `canonical/skills/todo/SKILL.md`,
`canonical/commands/user/handoff.md`,
`canonical/principles/memory/session-protocol.md`.

**What the boundary buys.**

| Problem | How it is solved |
|---|---|
| Resuming after an interruption | The session protocol says what to read where: `SESSION-BOOTSTRAP.md` in a project, the git state in a repo. |
| Carrying a long task across sessions | `/user:handoff` rewrites `SESSION-BOOTSTRAP.md` with what this session verified, the entry point to resume from, and the risks left open — then appends one timestamped handoff note. Major handoffs are reviewed by PM and Researcher before the session ends. |
| Tying the work record to git | `/log` keeps one append-only file per day. The commit command appends the `[commit]` entry before committing, and `log-check` cross-checks entry timestamps against git evidence. |
| Deciding which area work belongs to, on any device | Routing follows the affiliation of the work, not the device. The resolver tries four axes in a fixed order: an explicit `--area` when the task identifies its area, then the path inside the workspace, then the repo's remote outside it, and only then the device default `WORK_AREA_DEFAULT`. The contract is stated once, in the `/log` skill; other modules point at it. The harness bakes the device default at build time, and `doctor` checks it against the area registry. |
| Transient context vs. persistent knowledge | Session context is offloaded to files and referenced by path. What persists is sorted by kind: decisions to `DECISIONS.md`, gotchas to project memory ("never store ephemeral state"), raw records to the log — and the bootstrap file stays an index under 100 lines. |

How the two sides meet — one script, one registry, four routing axes — is in §4.4.

### 3.6 Agent capabilities differ

**Problem.** The same harness runs on four agents whose capabilities differ, and its instructions
described them in one voice: a statement that held on one agent was contradicted on another.

**Capability is stated at three layers.** "Subagents can be spawned" is not one statement but
three, and the always-on entry separates them so that none cancels another. The *behavior* is the
same on every agent: never report a tool as missing before trying it. The *agent* decides what
can exist at all, and the difference is recorded once in conditional blocks — Claude Code spawns
through the `Agent` tool with `subagent_type`; OpenCode and DeepSeek Harness have a `subagent`
tool, with no role argument on DSH; Codex CLI's documentation describes no spawn call — a custom
agent runs only on an explicit request that names it. Trying never overrides a recorded limit.
The *session* decides what is present now: that is a fact to establish and then to declare,
under the same confidence levels as any other environment fact.

The difference is recorded rather than smoothed over. A rule that holds on one agent only is
written next to the rule it qualifies, in an agent-conditional block; and what a projection cannot
keep is listed with the projection ("What a projection cannot keep", in §6).

## 4. How the Harness Works

### 4.1 Layered instructions

```text
entry  (CLAUDE.md / AGENTS.md)
  │
  ├── Tier 1 — always-on, 11 memory modules
  │     security · refusal-protocol · quality-assurance · error-handling
  │     git-conventions · project-conventions · session-protocol · identity
  │     user-profile · knowledge-boundary · web-search
  │
  ├── Tier 2 — on demand, 6 memory modules
  │     subagents · workflow-discipline · investigation-protocol          via a skill
  │     error-recovery · review-ceremony · planning-artifacts             via a pointer
  │
  └── Task context — loaded when the task calls for it
        commands · role agents · templates
```

**Files.** `manifest.yaml` (`content.principles.tier1`: the load order is a build input, not a list
in the entry), `canonical/principles/entry.md`, `canonical/principles/memory/` and
`canonical/skills/`.

**Two rules keep the split sound.**

- **Unloaded is not in force.** The entry's priority chain: "Unloaded Tier-2 rules are NOT in
  effect — do not reconstruct them from skill descriptions." A floor sentence or a skill
  description says *when* to load a module and never stands in for it, so it can stay short
  without becoming a looser copy of the rule.
- **Skills are triggers, not containers.** The three protocol skills share one shape: a description
  that says when they apply, a yield rule that defers to a project's own workflow, and an
  instruction to read the memory module that holds the rules — "Do not rely on this skill file for
  the actual rules."

**The same split on four agents.** Claude Code gets a thin `CLAUDE.md` that imports the eleven
Tier-1 modules. OpenCode, Codex CLI and DeepSeek Harness get a flat `AGENTS.md` with Tier-1
inlined. On-demand loading is built the same way for all four: the memory directory is deployed
under each agent's home, and a pointer written `{{ref:principles/memory/<name>.md}}` in canonical
text resolves at build time to that agent's own copy — `~/.claude/memory/…` for Claude Code,
`~/.config/opencode/memory/…` for OpenCode, and so on.

The always-on layer is where the working discipline lives: confirmation gates for destructive and
externally visible actions, a collaboration contract (understand what matters, advise, leave the
decision with the user), a review lane chosen from the staged diff, diagnose-before-edit error
handling, declared confidence levels for factual claims, and a session protocol that loads the rest
on demand.

### 4.2 Task lifecycle

A change moves through fixed points. Each one is owned by an always-on module, and the procedure
behind it is loaded only when the point is reached. Module names below are under
`canonical/principles/memory/`.

| Point | What happens | The rule lives in |
|---|---|---|
| Classify | Before any change-type task: Level 1 for mechanical work or one simple review point, Level 2 for one complex or 2–3 review points, Level 3 for design decisions, significant unknowns or 4+ review points. The level sets the depth of preparation and verification; it does not add a confirmation gate at every step. | the entry's Task Classification Gate, `workflow-discipline.md` |
| Understand | Establish the intended outcome, the constraints and the main path from the conversation and the facts that can be checked. Clarify only an unknown that could change the goal, the approach, the cost or the risk, and pause only the work that depends on it. | `refusal-protocol.md` |
| Design and plan | Level 2 combines the two, Level 3 keeps them apart. A spec or a plan is reviewed before implementation and carries its approval in its header; skipping the document never skips clarification. | `project-conventions.md`, `planning-artifacts.md`, `review-ceremony.md` |
| Execute | Baseline checks before the edit, equivalent or stronger checks after it. Routine steps inside the agreed scope proceed without asking; a Change Brief at checkpoints reports the outcome, the files, the verification and any decision the user actually needs to make. | `workflow-discipline.md`, `quality-assurance.md` |
| On an error | Diagnose before editing: name the error, the location and two candidate causes, with the check that tells them apart. Fix attempts are budgeted — one at Level 1, two at Level 2 and 3 — and then the agent stops and escalates with its analysis instead of looping. | `error-handling.md`, `error-recovery.md` |
| Review | The lane comes from the staged diff. A `review` lane needs a fresh-context reviewer's verdict on the change itself (§3.3, §5.1). | `quality-assurance.md`, `review-ceremony.md` |
| Commit | The user sees the diff summary, the `lane:` line and the proposed message, and answers A (commit), B (commit and push) or hold. The commit entry is appended to the work log: when the log lives in the same repository it is staged and committed with the change — the one path allowed in after the review, classified again; when it lives in another repository, the commit comes first and the entry waits for that repo's next commit. | `git-conventions.md`, `/user:commit`, the `/log` skill |
| Hand off | `/user:handoff` rewrites `SESSION-BOOTSTRAP.md` and appends a handoff note; a major handoff is reviewed by PM and Researcher before the session ends. Work that ends without a commit, with items to carry forward, gets a `[session]` entry in the log. | `session-protocol.md`, `subagents.md` |
| Change the scope | New evidence that changes the goal, the main path, the scope or a committed cost or risk goes back to the user first, as finding → impact → recommendation → decision needed. | `refusal-protocol.md`, `workflow-discipline.md` |

The levels govern execution depth only. Independent review and git consent stay mandatory under
their own rules, including for a Level 1 behaviour change.

### 4.3 Subagent orchestration

**Problem.** A subagent can be relied on only on what it is given: a spawn prompt that says "review this" hands
over neither the objective nor the constraints. Nor is "blank" something a prompt can take for
granted, since a runtime may load project instructions for a subagent or fork the parent's context
(§3.3). A persona says who it is — not what it is told, what it may do, or how its work will be
judged. This harness specifies all four, and treats the third — what it is told — as the
orchestrator's to supply, whatever the runtime adds.

**Files.** `canonical/principles/memory/subagents.md`,
`canonical/templates/reviewer-spawn-template.md`, `canonical/agents/`,
`canonical/commands/user/consult.md`.

The reviewer spawn template is put to work in §3.3, together with the rules for a review.

| Mechanism | The question it answers | The rule |
|---|---|---|
| SCOPE CHECK | Is delegation worth it? | Delegate for an independent perspective, separable work or specialist context, and weigh the coordination cost. A complex task does not automatically need every role. |
| Role definition | Delegate to whom? | Four roles — architect, engineer, pm, researcher — each defined by a primary commitment, signature behaviours and anti-patterns. |
| Context passing | How does the subagent get what it needs? | Every spawn carries what the task needs: the governing spec, the objective, the guardrails. A missing element is either supplied or logged as a stated override. |
| Fresh context | Is the judgement the subagent's own? | Fresh context is a condition of the runtime, established rather than assumed: a subagent may be given project instructions, and a fork of the parent session carries its reasoning. Work that must be judged independently never goes to a fork of the session that did it, and the evidence of an implementation review records whether the reviewer reported holding the parent conversation or the reasoning behind the change: fresh (neither), inherited (either) or unknown. |
| Original objective | How does the goal survive retelling? | The objective is copied verbatim, never referenced. It anchors all subagent work to the original goal. |
| Execution guardrails | How is the scope held? | Six rules for every implementation task: one logical change at a time, stop if the scope expands, no unrequested changes, report uncertainty instead of guessing. |
| Escalation | How does a failed subtask come back? | When the fix-attempt budget is spent, the subagent stops and returns its full analysis to the coordinator: the error, the hypotheses tested, the results, the unknowns that remain. |

**Four roles, four commitments.** Each role card is built on one primary commitment, with the
signature behaviours and the anti-patterns that follow from it:

| Role | Primary commitment | Used for |
|---|---|---|
| `architect` | Coherent design that serves long-term system health | Design decisions, architecture review, trade-off analysis |
| `engineer` | Clean, maintainable code that solves the actual problem | Implementation, code review, debugging |
| `pm` | Clarity of goals, trackable progress, and stakeholder alignment | Planning, progress tracking, organizing complex work |
| `researcher` | Comprehensive understanding before action | Research, codebase exploration, investigation |

**One delegation, in order.**

1. Decide whether to delegate at all (SCOPE CHECK).
2. Choose the role.
3. Assemble the prompt against a context checklist: the governing spec, the objective copied
   verbatim, the execution guardrails. A required
   element that is missing is either supplied or logged as a stated override; without that, the
   delegation is blocked.
4. The subagent works inside the guardrails and reports back. When its fix-attempt budget is
   spent, it returns its full analysis to the coordinator instead of looping (Escalation).

**Copy the objective, reference everything else.** In a long-lived definition file, pointing to a
stable file beats inlining its content: "every copy is a sync obligation, and copies demonstrably
drift". The spawn prompt is the one place where the goal itself is copied verbatim, because a
reference would have to be chased and re-interpreted. The documented exception for inline text is
mechanics every role needs continuously — the four role files carry the same context-budget rule
under a `<!-- shared-section: … (keep in sync) -->` marker.

`/user:consult [persona]` is the one-command form: it passes the situation and the question to
the persona and brings the perspective back. Whether to
act on any of it stays with the user.

### 4.4 Workspace integration

```text
                      user
                        │
                        ▼
                  coding agent ◀── this repo: the instructions, skills and commands
                        │
        ┌───────────────┼────────────────┐
        ▼               ▼                ▼
   project repo      workspace      agent runtime
        │               │                │
   source code      TODO.md         sessions
   specs, plans     work logs       transcripts
   DECISIONS.md                     native memory
   SESSION-         area routing
     BOOTSTRAP.md
```

Published here: the instructions on the top arrow. Carried by the workspace and not published:
the middle column. Owned by the agent and never touched by the harness: the right column.

**One script, one registry.** The interface is stated once in the `/log` skill and referenced
by the other modules:

| Call | Returns |
|---|---|
| `area.py resolve [path] [--area ID]` | one line `area=<id> root=<abs> source=…`; `source` names the axis that decided |
| `area.py path root / projects / logs / reports / todo [--area ID] [path]` | the absolute path of that kind inside the resolved area |
| `area.py list` | every registered area: `id`, `root`, `remotes` |
| `area.py now` | the timestamp — the only time source |
| `area.py log-append` / `area.py log-check` | write one entry / verify `[commit]` entries against git |

`areas.toml` is the registry: one row per area, with its `id`, `root` and `remotes`. `resolve` and
`path` exit non-zero when no area was resolved, so a fall-through to a guessed area cannot happen
silently.

On the engine side the workspace is a soft dependency. The workspace path and the device's default
area are baked into the build; `doctor` checks the default against the registry, and prints `SKIP`
for a missing one — it was not checked — instead of passing or failing; and `deploy` has one step that writes outside
the agent directories — it compares the area the device declares with the user environment and asks
before writing it ([ARCHITECTURE.md](ARCHITECTURE.md) §8).

## 5. Design Case Studies

Three cases. Each one gives the problem, the design and the evidence; the last two also record
the alternatives that were rejected.

### 5.1 Commit review gate

**The problem, in one line.** "Significant changes need a review" leaves *significant* to be
judged by the model, and different models in different contexts judge it differently (§3.2).

**Files.** `canonical/scripts/commit-lane.py`, `canonical/principles/memory/quality-assurance.md`,
`canonical/commands/user/commit.md`, `tests/test_commit_lane.py`.

```text
git staged diff
      │
      ▼
commit-lane.py — classifies every staged path
      │
      ├── docs · data · housekeeping              → skip
      ├── only those, plus an unrecognised type   → ask
      └── code · config · instruction · test · …  → review
                                                      │
                                                      ▼
                                            independent review
                                                      │
                                                      ▼
                                            user consent: A / B / hold
```

**Each kind of work goes where it is done best.**

- **Mechanical judgement goes to code.** The lane follows from the *kind* of file touched, which
  can be read off the diff, so the same diff always yields the same lane and the class of every
  file is printed. The classifier looks at the path and the git mode, and the first match wins.
  What it asks is *can this change behaviour*: a migration is `schema`, a submodule pointer is a
  dependency change, and markdown in an instruction directory (`memory/`, `skills/`, `commands/`,
  `rules/`, wherever it sits: `.claude/rules/` counts) is `instruction`, because prompt text
  changes agent behaviour even though it is "just text". Only `docs`, `data` and `housekeeping`
  are inert. Three rules keep a change of type from slipping into that set: a rename is judged
  at the old path as well as the new one, a deletion by what the file was, and a type change by
  what it was and by what it is now — so a Python file turned into a symlink stays `code`, and a
  submodule removed under `docs/` stays a dependency change. A symlink is judged by the directory
  it stands in: this repository's own `.claude/skills` link decides which skills the agent loads,
  so retargeting it is `instruction`, not layout. A merge commit, when one is classified, is judged
  by what it brought to its first parent — its default listing names only what differs from every
  parent, so a merge that brings code would read as empty.
- **Understanding stays with the model.** The script decides whether a review is needed, not
  whether the change is any good. That is a fresh-context reviewer's judgement
  (`review-ceremony.md` says who reviews what): an approved plan is an input to that review,
  never a substitute for it. The commit message is still written by reading the diff.
- **Authority stays with the user.** After the review, the user sees the diff summary, the `lane:`
  line and the proposed message, and answers A (commit), B (commit and push) or hold. An earlier
  "go ahead" on the plan is not commit consent.

**It fails closed, and an override leaves a trace.** If the script cannot run, the lane is
`review`. An unrecognised file type gives `ask` rather than a guess, unless something else in the
diff already calls for a review. The lane describes the index at that moment, and the committed
diff must be the reviewed one: anything staged afterwards means going back to the staged diff,
not just running the script again. A user override is written into the commit message as
`Review skipped: <reason>`; "just commit" alone is not a reason.

**The order is part of the gate.** Stage, inspect the staged diff, take the lane, review, confirm
that the index is unchanged, commit. Both commands fingerprint the staged diff before the review —
a hash of what git has staged: each path, its mode and its content — and check it before
committing, so the committed diff is the reviewed one. A fix the review asked for is staged and
taken back through the earlier steps. Each command lets one more path in after the review — the
commit's own log entry, the overnight ledger — and classifies it again like any other file.
`/user:overnight` walks the order once per phase, in a dedicated worktree when one can be created
and otherwise on a new branch of the current workspace, and it identifies the task's changes by
its own edit record: a clean start proves nothing about what was written during the run.

**The decision logic is tested — and so is the prose.** `tests/test_commit_lane.py` pins 36
classification cases and 9 lane cases, and checks the rename, mode and repository-selection
rules against real git repositories — including the two cases the old rule got wrong: five docs
files are still `skip`, and one code file among many docs is `review`. Two more tests read the
instruction text itself — the file-count criterion must not creep back into any canonical
markdown, and both gate documents must point at the classifier.

### 5.2 Advisory collaboration

**The problem, in one line.** A rule file says what to produce, and says less about how to
*disagree*, when to *ask*, and when to stop asking (§3.4).

The rules in §3.4 were not written in one pass. `plans/advisory-collaboration.md` — created
2026-11-05, classified Level 3, its plan approved by PM and by Architect — is the plan that put
them in place, and it is kept as the record of how far they were checked.

**Eight scenarios.** The plan walks the finished rules through eight situations — a rewrite with no
clear benefit, a task that already has enough context, a user who keeps the original trade-off, a
dependency still unknown after several exchanges, new evidence mid-task, a goal that is learning
rather than output, a correction from the user, and an action that crosses a security or publishing
boundary — and records the expected behaviour for each. Two reviewers, PM and Architect, approved
the plan, and the PM's completion review checked all eight scenarios against the final rules. The
plan is also explicit about how far that evidence goes: "Scenario review is
qualitative evidence, not a claim of reliable behavior across deployed models."

**Read the plan as a design record.** It shows one iteration end to end: the objective; three
alternatives and why each was rejected (an opt-in advisor skill, because advice has to be
available in ordinary conversation; an entry paragraph alone, because the downstream rules would
still prescribe the incompatible behaviour; removing all gates, because the user's authority rests
on the real safety and publishing gates); what was taken out — exchange counts, short-task
exemptions, per-step confirmations, numeric delegation thresholds — and replaced by criteria that
bear on the decision; twelve files aligned across modules; and the measured result, 275 insertions
against 568 deletions. The repo's published history starts at this edition, so plans like this one
are where the evolution of the design can be seen.

### 5.3 DeepSeek Harness adaptation

**The problem.** The first three agents take instructions, commands, skills and role agents in
roughly the same shapes. DeepSeek Harness does not. The version the plan was written against
(0.2.2-rc.5) has two entry points for content: the user-level `AGENTS.md` and filesystem skills.
It has no markdown command directory — a slash command is a handler registered by a plugin — and
no markdown agent definition: an agent is a composition of plugins, and the model-facing
`subagent` tool takes no role argument. Its instruction loader reads no `@import`, and each
instruction chain has a budget of 65,536 bytes.

**The design.** No new mechanism. Each content kind is mapped onto one of the two entry points, and
every difference is declared in `adapters/dsh/adapter.yaml` (how an adapter projects canonical
content onto its agent is the subject of §6):

| In canonical | On DeepSeek Harness | Declared as |
|---|---|---|
| The entry and the 11 always-on modules | one flat `~/.dsh/AGENTS.md`: 28,233 bytes of the 65,536 budget (measured 2026-12-27) | `entry.renderer: flat-agents-md` |
| 5 skills | `~/.dsh/skills/<name>/SKILL.md`, unchanged | `skills` |
| 14 commands | 14 user-invocable skills, `skills/<id>/SKILL.md`; `/user:commit` becomes `/commit` | `commands.projection: skill`, `ref_style: bare` |
| 4 role agents | 4 model-only skills, `skills/role-<id>/SKILL.md`, hidden from the `/` menu | `agents.projection: role-skill` |

The engine changes were data-driven projections, with no branch that names the agent
([ARCHITECTURE.md](ARCHITECTURE.md) §1). A role reaches a child by convention instead of by
argument: the delegation prompt opens with `Call skill({ name: 'role-<id>' }) and follow it.`

**What could not be kept.** The plan records the loss rather than hiding it:

- `/name` loads the skill body into the conversation and continues; it does not expand a prompt for
  immediate execution.
- `allowed-tools` and `argument-hint` are dropped. The agent has no equivalent, and arguments are
  given in the same message.
- The `user:` namespace is dropped (`/user:commit` becomes `/commit`), and a host command with the
  same name wins. The adapter lists the reserved names, and `doctor` fails on a clash.
- Each delegation costs one extra `skill` call, to load the role card.
- The content is visible only in presets that mount `agent-instructions` and `skill-filesystem`:
  `standard` and `ptc` mount both, `minimal` mounts neither.

**What was rejected** (the plan's §6). A DSH plugin bundle that registers each command as a real
slash command: closest to the original semantics, but it needs a bundle installation with full
access, and it turns a content repository into a plugin to install. Not deploying commands at all:
it loses 23 entry points. For the roles, keeping the role information as prose in `subagents.md`
loses the signature behaviours and the anti-patterns; one preset per role is the most native form,
but needs a settings-merge axis that does not exist, and repeats about 50 lines of capability list
per role.

**The evidence.** `tests/test_dsh_adapter.py` pins eight contracts, among them: the tree has no
`commands/` or `agents/` directory; the entry is one flat file within the instruction budget;
commands become user-invocable skills and role cards model-only skills; a canonical `/user:<id>`
is projected to the bare name; every DSH path named in an artifact is produced by the build. The
deploy of 2026-11-30 wrote 73 targets to `~/.dsh` and left `status --agent dsh` at 73 `noop`.
Observed live in that session: the user-global `AGENTS.md` block was injected, and the session's
skill directory listed the four `role-*` skills and the three model-invocable commands, and none of
the user-only ones.

Still unverified, and recorded as such: how `/name` takes arguments, a subagent loading its role
skill, and how a large skill body is trimmed under compaction pressure. The full record, with its risks and open
questions, is `plans/dsh-adapter.md`.

## 6. Configuration Engine

`bin/harness` turns the canonical content into each agent's tree and moves it into place:

```text
canonical/                 agent-agnostic source of truth
  principles/  skills/  commands/  agents/
  templates/  scripts/
       │
       │   adapters/<agent>/adapter.yaml      what this agent needs done differently
       ▼
harness build    ──▶   build/<agent>/         rendered tree; gitignored; carries a build fingerprint
       │
harness deploy   ──▶   ~/.claude   ~/.config/opencode   ~/.codex   ~/.dsh
```

`bin/harness` is a Python package with a single third-party dependency (PyYAML). Its pipeline, CLI
contract and deploy model are described in [ARCHITECTURE.md](ARCHITECTURE.md).

### One canonical dialect, four surfaces

Canonical content is written once, in the repo's own dialect. Each adapter declares how to project
it onto its agent:

| | Claude Code | OpenCode | Codex CLI | DeepSeek Harness |
|---|---|---|---|---|
| Config root | `~/.claude` | `~/.config/opencode` | `~/.codex` | `~/.dsh` |
| Always-on entry | thin `CLAUDE.md` that imports the memory modules | flat `AGENTS.md` | flat `AGENTS.md` | flat `AGENTS.md` |
| A canonical `/user:<id>` reference becomes | `/user:<id>` | `/user-<id>` | `/user-<id>` | `/<id>` |
| Commands live at | `commands/user/<id>.md` | `commands/user-<id>.md` | `commands/user-<id>.md` | `skills/<id>/SKILL.md` |
| Who can start a command | the model, unless the command is user-only | the user only: commands are TUI-only | not the model; whether the runtime loads `commands/` is unverified | the model, unless the command is user-only |
| Role agents | Markdown + overlay (`tools`, `model`) | Markdown + overlay (`mode`, `model`) | TOML | model-only skills (`role-<id>`) |

The same mechanism projects frontmatter policy and agent-conditional blocks
(`<!-- agent:NAME --> … <!-- /agent -->`). A key the agent does not understand is dropped;
`model-invocable` maps onto the agent's own switch where it has one — Claude Code and DeepSeek
Harness. OpenCode and Codex CLI have no equivalent, so the key is dropped and nothing replaces it.
`{{home}}` resolves to each agent's own config root, so a shared rule never hardcodes one.

Who can start a command is where one canonical sentence has to mean different things on different
agents. "At session start, read `SESSION-BOOTSTRAP.md`" is an instruction the model carries out the
same way everywhere, but an order to run a command is not: it can be carried out on Claude Code
and DeepSeek Harness. It cannot on OpenCode, where commands are TUI-only, nor on Codex CLI, where
whether the runtime loads `commands/` at all is unverified. Rewriting every such sentence per agent
would multiply them, so the entry states the difference once, in an agent block for each of those
two: a command the instructions order the model to run is carried out from its deployed file, and a
command they only name is left to the user, who is asked to run it. That split rests on a rule
about the instruction text rather than on a marker, because these two agents drop `model-invocable`
from the deployed files: the text may order the model to run only a command the model may run. The
static check keeps that rule where it can — it refuses the orders it recognises — and a test holds
it, for the orders either of them recognises, for the repository as it is, because a sentence that
names the user ("If the user asks, run …") is not examined. Today the always-on text orders no
command outright; the model-invocable commands it mentions (`user:check-context`, `user:consult`)
are named, not ordered.

### What a projection cannot keep

The same table read the other way. A difference that cannot be expressed as data is recorded
instead of being left for a reader to discover:

| Agent | What is dropped or changed, and why |
|---|---|
| Claude Code | Nothing is lost: canonical is written in this form. `model-invocable: false` is written as the agent's own switch, `disable-model-invocation: true`. |
| OpenCode | `allowed-tools` and `model-invocable` are dropped — the agent has no equivalent; tool limits are expressed by pinning an `agent`, and commands are invoked from the TUI only. The `user:` namespace becomes a filename prefix. A role's canonical `tools` and `model` are dropped and redeclared by the overlay (`mode`, `model`). |
| Codex CLI | `allowed-tools` and `model-invocable` are dropped and nothing replaces them, so a user-only command carries no invocability marker on this agent. A role's `model` and `tools` are dropped and inherited from the parent session. `commands/` and `skills/` are not documented at the locations this adapter uses. |
| DeepSeek Harness | Commands and role cards become skills, with the losses listed in §5.3. |

The source is each `adapters/<agent>/adapter.yaml`: its `notes` block and its frontmatter policy.

### Guarantees

- **Ownership is an allowlist.** Each adapter names the entries it owns under the agent's home.
  Sessions, transcripts, credentials and everything else the adapter does not name are never
  touched. In `build/` and in the entries it owns in live, a link — a symlink or a junction — is
  one entry, at its own path: nothing is listed through one, and `build`, `deploy` and `status`
  refuse a build tree that holds one instead of writing or planning through it. What gets parked
  is the link itself, never what it points at.
- **Instruction text is checked before it ships.** `build` first reads the canonical text the way
  a compiler reads source. A `/user:<id>` reference that names no command — unknown, misspelt, or
  in another namespace; a command file that does not fit that spelling — outside
  `canonical/commands/user/`, or with a stem that is not an id; or model-facing text that
  unambiguously orders a user-only command (what counts as an order is in "Static checks on
  instruction text", below), stops the build and names the culprit: file and line for a reference,
  the path for a command file. All three render cleanly and would then ship: a reference that
  names nothing, a command file its reference does not reach on every agent, an order the model
  cannot carry out.
- **Park, never delete.** A destination that exists but was never deployed by the harness is not
  overwritten: it is skipped and reported as `asked`, and the deploy continues with the rest.
  `--park-unmanaged` takes it over: the original is moved into `state/parked/` before the copy
  lands. A dry run with the same flag lists the takeover, so the preview and the run count the
  same changes.
- **Stale builds are refused.** The fingerprint records both ends of a build: what it reads — the
  manifest, `canonical/`, `adapters/`, `vars.yaml`, `state/vars.local.yaml` and the resolved device
  values — and every file it wrote under `build/`. `deploy` refuses a tree whose inputs changed
  after it was built, and one that was changed afterwards: a file edited, a file gone, or one that
  nothing produced. Equal inputs prove only that nobody touched the sources, not that the files
  about to be copied are the ones those sources produce. A link under `build/`, or one at
  `build/` itself, counts as such a change. `build` refuses to write into a tree that holds one —
  it writes into that tree and prunes it, and through a link both would land somewhere else — and
  `status` and `deploy` refuse the tree of an agent they name while it holds one, `--force` or
  not: a target list that stops at a link would leave the entry out without a word. The engine's
  own code is not hashed: after changing `bin/harness/`, run `build` again.
- **Dangling references fail the build.** A `{{ref:…}}` slot whose target is not produced for that
  agent, or an `{{env:…}}` slot with no value on this device, stops `build` with a
  `build refused: …` message that names the culprit.
- **Device values are baked, not injected.** `{{env:…}}`, `{{ref:…}}` and `{{home}}` are resolved at
  build time, so a deployed file needs no runtime environment. There is no default device area: a
  fresh machine must declare one or the build fails.
- **The ledger closes the loop.** `deploy --record` stores what was deployed where. `status` then
  gives one verdict per destination — in sync (`noop`), to deploy (`deploy`, or `park-deploy`
  when a managed file was changed on disk and is parked first), or `ask` for a destination the
  ledger has never managed. Applying changes without `--record` is refused.

### Static checks on instruction text

**The same move as in §5.1, turned on the instructions.** The build runs two checks over the
canonical text (`bin/harness/lint.py`), because both mistakes render without a complaint and only
mislead afterwards. A `/user:<id>` reference must name a command that exists — a rule can otherwise
point at a workflow nobody can run, on four agents at once. Commands live in one namespace and are
spelled one way — one agent drops the namespace, so a second one would meet the first there — and
the check holds both sides to it: a reference is read as written (`/user:Uppercase` and
`/User:commit` are not `/user:commit`), and a command file outside `canonical/commands/user/` is
refused because `/user:<stem>` does not reach it on every agent. And model-facing text — the entry,
the memory modules, the role agents and the skills — may not order a user-only command (one the
model is not allowed to invoke) without saying that the user runs it: hiding such commands from the
model does not help when the instruction text itself tells the model to run one. Command bodies are
left out, because they mix model-facing steps with text addressed to the user. The check refuses
only an unambiguous order — a verb of the "run" kind aimed at the command, in a sentence that names
no user or ask and carries no negation — since a false positive would block the build. Each finding
names its place — `file:line` for a reference, the path for a command file; `build` refuses, and
`doctor` reports the same findings.

### Inside the engine

`bin/harness` is a package of small modules in four layers — content, dialect, orchestration and
wiring — built on two rules that keep it legible: no module in the engine decides by an agent's
name (the dialect comes from `adapter.yaml`), and exactly one module, `executor.py`, writes to a
live directory. The module table, with each module's responsibility, is in
[ARCHITECTURE.md](ARCHITECTURE.md) §1.

## 7. Verification and Limitations

**Three commands run on every push to `main` and on every pull request.**
[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs `harness build`, `harness doctor` and
`pytest` on Ubuntu and on Windows, on a checkout that holds nothing but the repository and
placeholder device values.

**The suite: 19 modules and 408 tests.** On Windows 407 pass and one is skipped, because it needs
a device-local deploy manifest; on Linux five more are skipped, because they need the Windows
registry or a directory junction. Which test pins which guarantee is tabled in
[ARCHITECTURE.md](ARCHITECTURE.md) §6. What the tests need on a fresh checkout is in §9.

**What this edition records as verified on the live agent.** The tests exercise the build for all
four agents; the live surface is not verified to the same depth. An item missing from this table
is not thereby verified.

| Agent | Recorded live verification |
|---|---|
| Claude Code | `/user:<id>` invocation through the `commands/user/` subdirectory (`check-context`, `consult`, `recover`; 2026-11-02) |
| OpenCode | The deployed always-on prompt, audited on 2026-11-03 (`tests/fixtures/opencode-harness-audit.md`) and re-derived from source by `tests/test_harness_prompt.py` on every run |
| DeepSeek Harness | The deployed tree and ledger at version 0.2.2-rc.5; what is still unverified — `/name` argument handling, subagents loading their role skill — is listed in `plans/dsh-adapter.md` |
| Codex CLI | No live verification is recorded. `AGENTS.md` and `agents/*.toml` sit where the docs put them; `commands/` and `skills/` are not documented at the locations this adapter uses. See the notes in `adapters/codex/adapter.yaml` |

### Scope

- **This is the public edition of a private repo**, so its history starts here. `records/`
  (decision, review, deployment and migration records) and `archive/` (retired content) are not
  published. A note in `AGENTS.md`, `DESIGN.md` and this file says so; the documents that cite
  them are kept as written.
- **The personal parts are templates.** The `identity` and `user-profile` modules, the
  `/user:company-git` command and the `identity` block of `vars.yaml` are published as `<...>`
  templates, not as anyone's actual configuration.
- **Companion workspace, kept on purpose.** Some commands and skills — workspace management,
  todo and log routing — read and write a sibling data repo with its own
  `scripts/area.py` and `areas.toml` (§3.5, §4.4). It is not published and is not reimplemented
  here: the boundary is part of the design. This repo owns the instructions and records only a
  pointer (`paths.workspace` in `vars.yaml`, `soft_dependencies` in `manifest.yaml`); the
  workspace owns the data. The engine treats it as a soft dependency — `doctor` prints `SKIP` for a
  missing registry instead of failing — but those workflows need it.
- **Content axis only.** The CLI deploys instructions, commands, agents, skills and support assets.
  The settings templates in `adapters/` (`${vars.…}` / `${secrets.…}` rendered from `vars.yaml` and
  a gitignored `state/secrets.env`) document the intended settings axis but are not deployed by
  `bin/harness` yet; Codex CLI and DeepSeek Harness declare no settings at all.
- **Roadmap.** None is published separately. `DESIGN.md` §7 is the phase plan of the retired engine.
  What this edition records as open is listed in `ARCHITECTURE.md` §10.
- **One person's setup is kept as the instance.** The content is published as it is used, not
  generalised. Identity values are `<...>` templates; the rest carries the author's working
  conditions, and a reader should expect to change some of it. Timestamps are Beijing time
  (`area.py now`, because agent shells run with `TZ=UTC`). Conversation is Chinese and code is
  English (`identity.md`, "Language Preference"). Several files are written for Windows shells:
  six mention PowerShell and two use `cygpath`. `vars.yaml` defaults the workspace path to the
  author's. §9 names the templates to fill in before the first build.

## 8. Exploring the Repository

Nothing needs to be deployed to understand the design. Start from the question:

| To understand | Start from | Walked through in |
|---|---|---|
| How the agent's behaviour is constrained | `canonical/principles/entry.md` | §3, §4.1 |
| Context engineering | `manifest.yaml` | §3.1, §4.1 |
| The design of the collaboration between user and agent | `plans/advisory-collaboration.md` | §3.4, §5.2 |
| The review gate | `canonical/scripts/commit-lane.py` | §3.2, §3.3, §5.1 |
| Multi-agent orchestration | `canonical/principles/memory/subagents.md` | §4.3 |
| Adapting to an agent's capabilities | `plans/dsh-adapter.md` | §3.6, §5.3 |
| How configuration is compiled | `bin/harness/renderer.py` | §6 |
| How a deploy is decided | `bin/harness/planner.py` | §6 "Guarantees"; [ARCHITECTURE.md](ARCHITECTURE.md) §5 |

The layout:

```text
canonical/            source of truth, agent-agnostic
  principles/           entry.md + memory/ (17 modules)
  skills/  commands/  agents/
  templates/  scripts/
adapters/             one directory per agent: adapter.yaml, templates, overlays
bin/harness/          the engine
tests/                19 test modules
docs/  plans/         specs, notes and plans — the current ones, and the others labelled in their header
ARCHITECTURE.md       the system as it is
DESIGN.md             historical design record of the first engine
manifest.yaml         content inventory, agent registry, always-on load order
vars.yaml             shared non-secret variables
.agents/  .claude/  .github/
                      the repo's own harness: configures agent sessions working ON this repo — never deployed
```

## 9. Building and Deploying

### Quick start

Requirements: Python 3.11+ (CI runs it on 3.12), PyYAML and pytest. `harness` below stands for
`python bin/harness/cli.py`.

```bash
git clone https://github.com/weeform/agent-harness.git
cd agent-harness
python -m pip install pyyaml pytest

# 1. Fill in the templates before the first build, which bakes them in —
#    build and doctor do not check them:
#      canonical/principles/memory/identity.md
#      canonical/principles/memory/user-profile.md
#      canonical/commands/user/company-git.md
#    The identity block of vars.yaml holds the same values for reference;
#    the engine does not read it.

# 2. Device values: neither has a usable default on a new machine.
#    Declare both; the file is gitignored.
mkdir -p state
cat > state/vars.local.yaml <<'EOF'
paths:
  workspace: ~/github/workspace     # any directory of yours (the author's layout; see Scope, §7)
  work_area_default: personal
EOF

# 3. Build, check, test — rerun the build after editing anything above
harness build       # canonical + adapters -> build/<agent>/
harness doctor      # 12 pre-flight checks; SKIP marks one that could not run
python -m pytest tests    # needs the build and the file above; see "What the tests need"

# 4. Deploy: preview, then apply with the same options
harness deploy --agent opencode --dry-run --no-env     # show the plan; change nothing
harness deploy --agent opencode --apply --record --no-env    # the plan is what lands
harness status --agent opencode
```

Run `build`, `doctor`, `deploy` and the tests in the same shell. Device values are resolved from
the environment first and from `vars.yaml` + `state/vars.local.yaml` second, and the build has to
match the values in effect. `--no-env` skips the device-area environment step, which exists for
the companion workspace described in §3.5 and §7.

A destination that exists but was never deployed by the harness is left alone and reported as
`asked`. `--park-unmanaged` takes it over, in the plan as well as in the run — so pass it to the
dry run too. A link on a destination's path is refused the same way, until `--park-links` is
given: it parks the link itself and then deploys. `status` names such a link on stderr and exits
with 1, because where the content behind it already equals the build's, its plan alone would read
as nothing to do. "Deploy safety in practice" below walks through the first case.

**What the tests need.** A fresh checkout has neither, which is why the build comes first above:

- `paths.work_area_default` in `state/vars.local.yaml`, the file written above. The test suite
  clears `WORKSPACE`, `WORK_AREA_DEFAULT` and `WORK_AREA` from the environment for every test, so
  an exported value is not enough: without the entry, the tests that render from the repository's
  own device values stop with `unknown environment slot 'WORK_AREA_DEFAULT'` — 10 of the 408 on a
  fresh copy, after a build.
- A current build. The tests compare what they render with `build/`, so `harness build` comes
  before `pytest`.

### Deploy safety in practice

A first deploy into a fresh OpenCode config directory that contains one file of the user's own:

```text
$ harness deploy --agent opencode --dry-run --no-env
would change: 73 | asked: 1 | total: 74

$ harness deploy --agent opencode --apply --no-env
refusing to apply 73 change(s) without --record: the ledger would desync ...

$ harness deploy --agent opencode --dry-run --park-unmanaged --no-env
would change: 74 | asked: 0 | total: 74

$ harness deploy --agent opencode --apply --park-unmanaged --record --no-env
changes: 74 | parked: 1 | asked: 0 | total: 74

$ harness status --agent opencode
summary: {'noop': 74}
```

*(output from the recorded 2026-11-30 deploy; the counts are that run's, not today's tree)*

The one `asked` destination is the file that was already there. It is left alone until the deploy
is told to take it over — the plan with that flag lists it as `takeover` — and its original
content is then kept under `state/parked/`.

## 10. Design History

The repository keeps its historical documents instead of rewriting them. [DESIGN.md](DESIGN.md)
(Chinese) is the design of the first engine, first written in 2026-09 and last extended in
2026-12. It is kept as written, and a table at its top says what changed since:

| In the first engine | Today |
|---|---|
| Engine `bin/cfg.py` (`render`, `migrate`, `status`, `doctor`, `mem`) | `bin/harness/` (`build`, `doctor`, `deploy`, `status`, `diff`) |
| Deployment by link / junction into the repo | Copy: live is a copy of `build/<agent>/` |
| `build/` tracked in git, staleness by manifest hash | `build/` gitignored and machine-specific; freshness by the build fingerprint |
| 16 commands when that engine was retired (2026-11-03), linked one by one | 14 commands, rendered and projected per agent |
| 3 Tier-2 modules, each loaded through a skill | 6 Tier-2 modules: three through a skill, three through a pointer |
| Agents: Claude, OpenCode, WorkBuddy (deferred) | Claude Code, OpenCode, Codex CLI, DeepSeek Harness |

A statement in a historical document is about the system as it was on the date it carries. When it
disagrees with [ARCHITECTURE.md](ARCHITECTURE.md), the latter is right about the present, and the
former is the record of why. Every document states its status in its own header; the full list —
current, design companion, open draft, dated notes, historical — is in ARCHITECTURE.md §11.

## License

[MIT](LICENSE)

If this repository gave you a useful idea, a star is appreciated.
