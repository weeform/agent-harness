# Harness Tips

Verified, reproducible fixes for agent-harness problems (OpenCode Desktop/TUI, plugins, tooling) —
**independent of this repo's deployment layer**. If the problem is about deploying agent-harness
(render/migrate/status/drift), it belongs in `.agents/skills/build-harness` / `deploy-harness` or `records/`, not here.

## Policy

- **Verified only.** An entry states problem → root cause (with file/log evidence) → fix → how it was
  confirmed. Unverified guesses stay out.
- **Stamp the version.** Record the app/harness version and date checked; an entry without them is stale
  by default.
- **Device-local fixes never deploy.** Anything installed under `~/.config/...` or patched locally is
  documented here plus its asset, never added to `canonical/` or `manifest.yaml`.
- **Keep it honest.** When an upstream release adds a real setting or changes the internals a fix
  depends on, update or retire the entry instead of leaving a broken recipe.

## Index

| Symptom | Fix | Verified |
|---|---|---|
| OpenCode Desktop markdown preview caps content at 768px; wide tables are cramped even after widening the review pane | GUI plugin injecting one scoped CSS rule (`docs/tips/opencode-desktop-preview-width.md`) | 2026-10-28, Desktop 2.2.0 |
| File tree keeps deleted files and misses new ones until the tab is remounted | Upstream gap: only opened files are watched; remount the tab via Settings or View → Toggle File Tree (`docs/tips/opencode-desktop-file-tree-stale.md`, includes rejected plugin routes) | 2026-10-28, Desktop 2.2.0 |

## Entry template

```markdown
# <Harness> — <symptom in one line>

**Status:** verified YYYY-MM-DD on <app/version>, <OS>.
**Scope:** device-local / repo-local / upstream-fixed (pick one).

## Problem
What the user sees, and what they expect instead.

## Root cause
Evidence: bundle/source path, log line, config location — not a guess.

## Fix
Exact steps, with the asset stored under `docs/tips/assets/` when it is a file.

## Verification
Which command, log line, or visual check proved it works.

## Disable / revert
How to undo it.

## Caveats
What breaks it: internals, experimental APIs, upstream releases.
```
