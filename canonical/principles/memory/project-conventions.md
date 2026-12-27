# Project Conventions

## Working Directory

Project work lives in the projects area of the resolved work area:

{{env:WORKSPACE}}/<area>/projects/

Resolve <area> with `{{env:WORKSPACE}}/scripts/area.py path projects` (routing precedence is stated once in the `/log` skill, "Routing Precedence").
The device default area (`{{env:WORK_AREA_DEFAULT}}` on this device) is fallback only for new artifacts.

The projects area is inside the workspace git repo:
- state/docs are committed
- scratch/ is gitignored
- sub-projects that become their own .git repos are ignored by workspace

## Context Window Monitoring

Do not proactively announce context warnings.
If the user asks, run /user:check-context.

Subagents have independent context windows; their usage is not shown in the main session meter.

## When a Spec or a Plan Is Needed

- **Spec** — unresolved scope or outcome choices that need a durable agreement; multi-session
  work or meaningful tradeoffs; cross-role review required.
- **Plan** — multi-step changes (2+), unfamiliar codebase, multi-session work, complex refactors.
- **Skip both** — clear bug fix, bounded work whose outcome, constraints and approach are
  already clear, user already provided a complete spec, purely mechanical change. Skipping the
  document never skips clarification: `{{ref:principles/memory/refusal-protocol.md}}` still applies.

Session lifecycle (start/during/end/compaction) is defined in
{{ref:principles/memory/session-protocol.md}}.

Paths, format, lifecycle states, terminal handling, SESSION-BOOTSTRAP bookkeeping and
templates: `{{ref:principles/memory/planning-artifacts.md}}` — load when actually writing one.
