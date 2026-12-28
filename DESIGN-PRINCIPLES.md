# DESIGN-PRINCIPLES — design principles, how the harness works, and case studies

[English](DESIGN-PRINCIPLES.md) | [中文版](DESIGN-PRINCIPLES.zh-CN.md)

The design ideas behind the harness, walked through with the files to read for each.
[README.md](README.md) is the overview and quick start; [ARCHITECTURE.md](ARCHITECTURE.md) is
the reference for what the system is; [DESIGN.md](DESIGN.md) is the historical design record of
the first engine.

§1 states six design principles, §2 shows how the harness works, and §3 gives three case studies
in full.

## 1. Design Principles

Six principles. Each one states the problem it answers and the rule that answers it; §2 shows the
mechanisms and the flow of a task, and §3 gives three cases in full.

### 1.1 Context is a limited resource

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

§2.1 shows the layers this produces and how the same split reaches four agents.

### 1.2 Deterministic decisions belong in code

**Problem.** "Significant changes need a review" is easy to write and hard to apply: *significant*
is then judged by the model, and different models in different contexts judge it differently. This
gate used to count files and lean on doubt, so a five-file log commit looked riskier than a
one-file behaviour change.

The principle: a decision that can be read off its inputs — here, the *kind* of file a staged diff
touches — is made by a script, printed with the class of every file, and pinned by tests, so the
same diff always yields the same answer. What the script cannot judge it does not pretend to:
understanding stays with the model, and authority stays with the user. The gate is walked through
in §3.1. The same move is made on the instruction text itself
([ARCHITECTURE.md](ARCHITECTURE.md) §4).

### 1.3 Independent review needs independent context

"Independent" bundles three things that a runtime can provide separately:

| | The question it answers | What secures it |
|---|---|---|
| Independent reviewer | Did this agent write the implementation? | Who is spawned: an agent that did not |
| Fresh context | Does it carry the reasoning and the conclusions of the work it judges? | The runtime — a clean subagent starts without them; a fork of the session that did the work carries them |
| Explicit context contract | Does it receive the objective, the constraints and the material? | The spawn prompt (§2.3) |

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

### 1.4 Advice, decisions and authorization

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

### 1.5 Persistent state lives outside the session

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

How the two sides meet — one script, one registry, four routing axes — is in §2.4.

### 1.6 Agent capabilities differ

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
keep is listed with the projection ("What a projection cannot keep", in [ARCHITECTURE.md](ARCHITECTURE.md) §3).

## 2. How the Harness Works

### 2.1 Layered instructions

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

### 2.2 Task lifecycle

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
| Review | The lane comes from the staged diff. A `review` lane needs a fresh-context reviewer's verdict on the change itself (§1.3, §3.1). | `quality-assurance.md`, `review-ceremony.md` |
| Commit | The user sees the diff summary, the `lane:` line and the proposed message, and answers A (commit), B (commit and push) or hold. The commit entry is appended to the work log: when the log lives in the same repository it is staged and committed with the change — the one path allowed in after the review, classified again; when it lives in another repository, the commit comes first and the entry waits for that repo's next commit. | `git-conventions.md`, `/user:commit`, the `/log` skill |
| Hand off | `/user:handoff` rewrites `SESSION-BOOTSTRAP.md` and appends a handoff note; a major handoff is reviewed by PM and Researcher before the session ends. Work that ends without a commit, with items to carry forward, gets a `[session]` entry in the log. | `session-protocol.md`, `subagents.md` |
| Change the scope | New evidence that changes the goal, the main path, the scope or a committed cost or risk goes back to the user first, as finding → impact → recommendation → decision needed. | `refusal-protocol.md`, `workflow-discipline.md` |

The levels govern execution depth only. Independent review and git consent stay mandatory under
their own rules, including for a Level 1 behaviour change.

### 2.3 Subagent orchestration

**Problem.** A subagent can be relied on only on what it is given: a spawn prompt that says "review this" hands
over neither the objective nor the constraints. Nor is "blank" something a prompt can take for
granted, since a runtime may load project instructions for a subagent or fork the parent's context
(§1.3). A persona says who it is — not what it is told, what it may do, or how its work will be
judged. This harness specifies all four, and treats the third — what it is told — as the
orchestrator's to supply, whatever the runtime adds.

**Files.** `canonical/principles/memory/subagents.md`,
`canonical/templates/reviewer-spawn-template.md`, `canonical/agents/`,
`canonical/commands/user/consult.md`.

The reviewer spawn template is put to work in §1.3, together with the rules for a review.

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

### 2.4 Workspace integration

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

## 3. Design Case Studies

Three cases. Each one gives the problem, the design and the evidence; the last two also record
the alternatives that were rejected.

### 3.1 Commit review gate

**The problem, in one line.** "Significant changes need a review" leaves *significant* to be
judged by the model, and different models in different contexts judge it differently (§1.2).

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

### 3.2 Advisory collaboration

**The problem, in one line.** A rule file says what to produce, and says less about how to
*disagree*, when to *ask*, and when to stop asking (§1.4).

The rules in §1.4 were not written in one pass. `plans/advisory-collaboration.md` — created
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

### 3.3 DeepSeek Harness adaptation

**The problem.** The first three agents take instructions, commands, skills and role agents in
roughly the same shapes. DeepSeek Harness does not. The version the plan was written against
(0.2.2-rc.5) has two entry points for content: the user-level `AGENTS.md` and filesystem skills.
It has no markdown command directory — a slash command is a handler registered by a plugin — and
no markdown agent definition: an agent is a composition of plugins, and the model-facing
`subagent` tool takes no role argument. Its instruction loader reads no `@import`, and each
instruction chain has a budget of 65,536 bytes.

**The design.** No new mechanism. Each content kind is mapped onto one of the two entry points, and
every difference is declared in `adapters/dsh/adapter.yaml` (how an adapter projects canonical
content onto its agent is the subject of [ARCHITECTURE.md](ARCHITECTURE.md) §3):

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
