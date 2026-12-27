---
model-invocable: false
description: Archive completed task detail documents in workspace (archive tasks / 归档).
---

# Workspace Archive (/user:workspace-archive)

Archive completed task detail documents. This command moves files only; TODO entry edits stay
in `todo`.

Workspace root: `{{env:WORKSPACE}}`

## Process

1. Resolve area:
   - `python "{{env:WORKSPACE}}/scripts/area.py" path todo`
2. Read resolved `TODO.md` and find completed items pointing to detail docs.
3. Build move plan (source → destination) for each existing detail doc.
4. Show the plan and ask for explicit confirmation.
5. Execute moves only after confirmation.
6. Report moved count, skipped count, and any missing source files.

## Guardrails

- Never delete files.
- Never move files outside workspace.
- If destination exists, stop and ask (no overwrite by default).
