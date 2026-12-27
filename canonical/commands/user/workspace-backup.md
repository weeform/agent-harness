---
model-invocable: false
description: Backup the resolved area's TODO.md into workspace backups (backup todos / 备份).
---

# Workspace Backup (/user:workspace-backup)

Create a timestamped backup of the resolved area's `TODO.md`.

Workspace root: `{{env:WORKSPACE}}`

## Process

```bash
AREA_ROOT=$(python "{{env:WORKSPACE}}/scripts/area.py" path root)   # resolved area, not device default
DATE=$(python "{{env:WORKSPACE}}/scripts/area.py" now --format %Y%m%d)   # Beijing date; agent shells run TZ=UTC — `date` is 8h off
mkdir -p "{{env:WORKSPACE}}/backups"
cp "$AREA_ROOT/TODO.md" "{{env:WORKSPACE}}/backups/todo_${DATE}.md"
```

If either `area.py` call errors or prints nothing, stop — never create a backup with an empty date.

After backup, report:

- backup file path
- total backups count
- cleanup suggestion when count > 12
