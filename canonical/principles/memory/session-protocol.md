# Session Protocol

## Load on Demand, Not by Memory

Context loading is not automated. At session start, read SESSION-BOOTSTRAP.md (project) or check the git state (repo) before answering anything non-trivial.

- `{{env:WORKSPACE}}` tasks/logs: routed by the `/log` and `/todo` skills (workspace `AGENTS.md` documents the resolver)
- Tasks: the resolved area's `TODO.md` (`area.py path todo`) — never a root `TODOs.md`
- Work logs: routed by affiliation per the `/log` skill
- Long-term memory: consult the project's persistent memory for the current repo or topic — gotchas, build quirks, past decisions

---

## During

### Subagent Delegation Rules

**SCOPE CHECK:** choose direct work or **DELEGATE** based on the value of an independent
perspective, separable work, specialist context, and the coordination cost. Small cohesive
work can stay direct. Check actual dependencies and risk rather than treating wording such as
"simple" or "quick" as evidence. Reassess when scope or uncertainty changes. Required
independent reviews still apply.

Spawn mechanics — model selection, required context, execution guardrails, context checklist:
`{{ref:principles/memory/subagents.md}}` (load via the subagent-delegation skill when needed).

### General

- Offload details to files and reference them by path; update SESSION-BOOTSTRAP.md after significant progress; log decisions to DECISIONS.md.
- **Project memory: auto-remember** — one fact per file, check the index first. Triggers: repo gotcha or build quirk, non-obvious debugging finding, investigation conclusion or dead-end, user feedback on how to work, user-stated preference (escalate to `{{ref:principles/memory/user-profile.md}}`). Never store ephemeral state (today's git status, transient errors).
- **Behavior preference observation** — record preference signals (active engagement, explicit dismissal, correction, consistent patterns) as "User prefers/dismisses {what}: {context/reason}". Never treat absence of interaction as a signal.
- **Preference consumption** — before judgment calls, apply stored preferences silently (recent overrides older; never mention retrieval). Trigger table: `{{ref:principles/memory/subagents.md}}` "Preference Consumption".

---

## Handoff

Prompt for one at plan/phase completion, around 50% context, or before a large new effort: ask the user to run `/user:handoff`. Major handoffs get PM + Researcher review (`{{ref:principles/memory/subagents.md}}` "Reviewed Handoffs").

## End

Committing is the log trigger: `/user:commit` writes the commit entry, so ending right after a commit needs nothing else. A `[session]` entry is only needed when work ends without a commit and unfinished items must be carried forward.

## After Compaction

Read SESSION-BOOTSTRAP.md first, acknowledge in one line ("Recovered context. Continuing with [task]."), and ask only if critical information is missing.

## SESSION-BOOTSTRAP.md

Standard sections: `Current State`, `Key Files`, `Next Actions`, `Open Questions`, `Handoff Notes`. Current focus only, under 100 lines, index rather than duplicate; archive history to HISTORY.md or DECISIONS.md.
