---
model-invocable: false
description: Check workspace structure and health (workspace status / 检查workspace / show workspace structure).
---

# Workspace Check (/user:workspace-check)

Inspect workspace structure and report freshness/anomalies. This command owns file-layer
inspection only; TODO content decisions stay with `todo`.

Workspace root: `{{env:WORKSPACE}}` (resolved at build time).

## Process

1. List top-level directories and identify active work area.
2. Report:
   - each area's `TODO.md` last-updated time
   - log recency
   - backups count
   - reports count
3. Flag anomalies:
   - missing expected directories
   - stale backups
   - stray files at workspace root

## Output

Provide a concise status report in the user's language:

- Healthy items
- Warnings
- Suggested next command (`/user:workspace-backup`, `/user:workspace-clean`, or `/user:workspace-archive`)
