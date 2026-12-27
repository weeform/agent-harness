---
name: log
description: Append a work log entry to today's log file. Records work progress, commits, events, and session summaries. Triggers "log", "记录", "/log"; the commit command calls it for the commit entry.
---

# Work Log (/log)

Daily work record: one file per day, append-only.
Logs are raw records; weekly reports (/weekly-report) are compiled from them — the two never duplicate content.

## Log Location

Logs live under the **resolved area**, one root per affiliation (`{{env:WORKSPACE}}/<area>/logs/`). Resolve first, never assume the device default:

```bash
AREA_DIR=$(python "{{env:WORKSPACE}}/scripts/area.py" path logs)   # absolute path for this task
```

This section states the contract with the workspace once — its interface, then the routing precedence. Other modules refer here instead of restating it; never derive an area or an area path by hand.

### Workspace Interface

One script, one registry:

```text
{{env:WORKSPACE}}/scripts/area.py     the resolver, the time source, and the writer of log entries
{{env:WORKSPACE}}/areas.toml          the registry: one row per area — id, root, remotes
```

| Call | Returns |
|------|---------|
| `area.py resolve [path] [--area ID]` | one line `area=<id> root=<abs> source=…`, where `source` is the axis that decided — `explicit`, `path`, `remote` or `default` (table below) |
| `area.py path root / projects / logs / reports / todo [--area ID] [path]` | the absolute path of that kind inside the resolved area |
| `area.py list` | every registered area: `id`, `root` (relative to the workspace), `remotes` |
| `area.py now` | Beijing time — the only time source (see Time Source) |
| `area.py log-append` / `area.py log-check` | write one entry / verify `[commit]` entries against git (see Time Source) |

- Inside an area: `logs/YYYY-MM/YYYY-MM-DD.md`, `TODO.md`, `projects/`, `reports/`. `area.py list` gives the id of each area.
- The device's declared default area is the environment variable `WORK_AREA_DEFAULT` (on this device at build time: `{{env:WORK_AREA_DEFAULT}}`). The script reads the variable from the process environment — not the value baked into this text — and uses it only as the last axis.
- `area.py path …` prints a path only. When the area is not obvious, run `area.py resolve` as well: it also says which axis decided, so a fall-through to the device default is visible.
- `resolve` and `path` exit non-zero when no area was resolved — an unknown `--area`, a default that is not registered, or nothing matched. Stop and ask; never substitute a guessed area.

### Routing Precedence

**Routing follows the affiliation of the work, not the device** (both machines are mixed-use). The resolver tries four axes in a fixed order:

| # | Axis | Applies when |
|---|------|--------------|
| 1 | **Explicit `--area`** | The task already identifies its area: the user named it, or the entry's content clearly belongs to one affiliation — employer tasks → the employer's area; learning / social / life → `personal` (definitions per workspace AGENTS.md). It outranks every automatic axis. |
| 2 | **Path prefix** | The path is inside the workspace: the longest matching area `root` wins. |
| 3 | **Git remote** | The path is outside the workspace: `origin` is normalized (`ssh` / `https` / `.git` forms) and matched as `host/org` against `remotes`. Inside the workspace the repo's own origin says whose repo it is, not whose task it is, so it never routes. |
| 4 | **Device default** | Nothing matched: the `WORK_AREA_DEFAULT` environment variable — the tiebreaker, never the primary router. |

Decide axis 1 first: if the task identifies its area, pass `--area`. Otherwise hand the resolver the session's path and let axes 2–3 decide. An area with no `remotes` is not reached through a repo's origin: it resolves by `--area`, by path, or as the device default.

Above the resolver sits the project: a project-level log convention (its AGENTS.md / CLAUDE.md) wins — project convention > resolver > device default.

Synced-repo caution: both machines may append to the same day file — `git pull` before appending.

Create the file if missing, header `# Work Log — YYYY-MM-DD`.

## Scope Filter

Record only work-related content (personal learning counts, tag `#learning`):
task progress, workflow improvements, work-relevant technical insight.
Skip: pure chit-chat, general knowledge exploration unrelated to work.

**Test:** Is this about task progress / work method / technical insight? Yes → record. No → skip.

## Entry Format

Append to the end of the file:

```markdown

## HH:MM — [one-line title]

- **Did:** [what was done]
- **Progress:** [how far along] (optional, only if meaningful)
- **Problem:** [issue hit] (optional)
- **Solution:** [how it was resolved] (optional)
- **Learned:** [methodology / technical takeaway] (optional)
- **Tags:** #tag1 #tag2
```

**Simplification rule:** omit empty fields, never write "None". Minimal entry:

```markdown

## 14:32 — Debug Root API

- **Did:** Sent Root/Segment API requests via Bruno, mapped the response structure
- **Tags:** #infra
```

## Entry Types

| Type | Title format | Notes |
|------|--------------|-------|
| Work entry (default) | `## HH:MM — Title` | Fields as above |
| Event | `## HH:MM — [event] Title` | External events: `Event:` / `Impact:` (optional) / `Tags:` #event |
| Commit | `## HH:MM — [commit] Message` | What changed / why, `Tags:` #commit |
| Session summary | `## HH:MM — [session] Summary` | Group the session's work by topic, `Remaining:` for unfinished items, `Tags:` #session |

## Tags

Free-form, no predefined set. Common: `#infra` `#learning` `#claude-config` `#commit` `#session` `#event` `#debug` `#review`

## Entry Language

Follow the project's documentation language (see its AGENTS.md). Default: Chinese with technical terms in English.

## Time Source (hard rule)

Entry timestamps and the choice of "today's file" come from one script — never written by the model, never taken from the shell `date`, never estimated from context:

```bash
python "{{env:WORKSPACE}}/scripts/area.py" log-append --type work --title "<one-line title>" <<'EOF'
- **Did:** ...
- **Tags:** #...
EOF
```

- Why: agent shells run with TZ=UTC (injected by Claude Code Router), so `date` is 8 hours behind Beijing. The script reads the UTC clock +8h, stamps the entry, and appends to `<area>/logs/YYYY-MM/<Beijing date>.md` itself. Its output line names the file — use that path for `git add`.
- The script's output is already Beijing time — do not shift it again. Do not use the model's context date to decide "today".
- Body channels: a Git Bash heredoc (above) or `--body-file <file>`. On Windows PowerShell 5.1 the pipeline re-encodes non-ASCII to `?` — always use `--body-file` there.
- Resolve the area first (Log Location above); pass `--area ID` when routing was decided by entry content. Append the same content through `--type commit|session|event` for those entry types.
- After both machines append to the same day file, a git merge may conflict at the file end: keep BOTH entries, ordered by timestamp.
- A backfilled entry lands in the file of the day it is written; put the original date in the body.
- `python "{{env:WORKSPACE}}/scripts/area.py" log-check --commit <rev>` (or `--date <day>`) cross-checks `[commit]` entry timestamps against git evidence.

## Manual Flow

1. Extract content from the user's input; if too brief, fill in fields from current session context
2. Append via the log-append command above
3. Confirm: `✅ Logged to <log path>`

## Conventions

- Append-only: never modify or delete existing entries
- Timestamps and file placement are owned by the log-append script (see Time Source); entries are Beijing time, HH:MM (24h); multiple entries per day allowed
- Log file = raw record; weekly report = AI-processed summary, no content overlap
