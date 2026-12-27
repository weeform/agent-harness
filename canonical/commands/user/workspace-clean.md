---
model-invocable: false
description: Clean old workspace backups with explicit confirmation (clean backups / 清理备份).
---

# Workspace Clean (/user:workspace-clean)

Clean old backup files in workspace while preserving recent history.

Workspace root: `{{env:WORKSPACE}}`

## Process

1. List files in `{{env:WORKSPACE}}/backups/`.
2. Sort by date from filename (`todo_YYYYMMDD.md`).
3. If file count <= 12, report "no cleanup needed" and stop.
4. If > 12, propose deletion list (oldest first, keep newest 12).
5. Ask for explicit confirmation.
6. Delete only confirmed files.
7. Report deleted/kept counts.

## Guardrails

- Never delete outside `{{env:WORKSPACE}}/backups/`.
- Never delete without explicit confirmation.
