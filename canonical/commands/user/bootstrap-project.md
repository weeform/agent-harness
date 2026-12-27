---
model-invocable: false
description: Create a new project workspace in the resolved projects area
allowed-tools: Bash, Write
---

Create a project workspace with the standard structure.

Usage: /user:bootstrap-project [project-name]

## Process

1. **Resolve the target.** Project name from $ARGUMENTS (ask if empty). Area resolved with
   `python "{{env:WORKSPACE}}/scripts/area.py" path projects` — the workspace-integration
   example in one line. Create the standard project tree from
   `{{ref:principles/memory/planning-artifacts.md}}`; do not restate or extend it here.
   PROJECT-SUMMARY.md and archive/ are lifecycle artifacts — they appear as the project
   evolves, not at creation.

2. **Initialize files.**
   - SESSION-BOOTSTRAP.md — Status ACTIVE, the standard sections per
     `{{ref:principles/memory/session-protocol.md}}` (Current State, Key Files, Next Actions,
     Open Questions, Handoff Notes)
   - DECISIONS.md — Active/Superseded sections, DEC-### template
   - BACKLOG.md — Active/Completed/Out of Scope sections, item template

3. **Report.** Location, files created, and the next step: `/user:plan-work` if the first task
   is complex enough to need a spec, otherwise straight to work under the always-on gates.
