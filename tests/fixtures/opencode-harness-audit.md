# OpenCode harness prompt — deployed audit

Reviewer-facing snapshot of what OpenCode actually loads as always-on instructions,
plus the checks run against it. Regenerate with the command at the bottom; the
byte-exact prompt is **not** duplicated here (see "Why no copy" below).

> **Snapshot of 2026-11-03.** The counts and section names below are those of that day's build:
> 16 commands, and an "Area Routing" section in the prompt. The routing rules have since moved
> into the `/log` skill, which the prompt only points at. This file is kept as the record of that
> audit; what holds today is enforced by `tests/test_harness_prompt.py`, and the current layout is
> described in `ARCHITECTURE.md`.

- Date: 2026-11-03
- Deployed path: `~/.config/opencode/AGENTS.md` (copy of `build/opencode/AGENTS.md`)
- Pinned by: `tests/test_harness_prompt.py` — the artifact must equal a fresh render of
  `canonical/`, compared on every run; no hash or size is stored here
- Structure: 12 × H1 (entry + 11 Tier-1 memory modules), `---` separators between modules
- Device values: baked at build time (`{{env:WORKSPACE}}` / `{{env:WORK_AREA_DEFAULT}}`) — no runtime env, no plugin
- Tier-1 order: `manifest.yaml` → `content.principles.tier1` (the entry no longer lists it)

## Checks

| Check | Result |
|---|---|
| Canonical command dialect (`/user:`) left in the artifact | ✅ 0 |
| Agent-conditional markers leaked (`<!-- agent`) | ✅ 0 |
| `/cmd` references resolve to a deployed command | ✅ all (16 commands deployed) |
| `{{ref:...}}` slots all resolve to live paths / section names | ✅ no slot left unrendered |
| `~/.claude/...` pointers (another agent's root) | ✅ 0 |
| Retired skills referenced (`help-commands`, `session-trace`, `claude-health-check`) | ✅ 0 |
| Tier-1 load order matches `manifest.yaml` | ✅ 11 modules, manifest order |
| Web-search tool chain matches this agent (opencode branch: `webfetch`/`websearch`) | ✅ |
| Legacy bare `$WORK_AREA` | ✅ 0 (renamed to `{{env:WORK_AREA_DEFAULT}}`, semantics = fallback only) |
| Area routing contract present in the prompt | ✅ "Area Routing" section, resolver + `areas.toml` |
| Device values baked into the artifact | ✅ no env slot left; absolute paths in the live copy |
| Claude-only tool names (`ToolSearch`) | ✅ 0 (fixed) |
| Legacy env key `$CLAUDE_CONFIG` as a path root | ✅ 0 (fixed; the word survives only as the P3 legacy note) |
| Command assuming a Claude built-in (`/context`) | ✅ 0 (fixed: opencode branch calls `context-usage.py` via the local API) |
| Build-repo vocabulary in the prompt (`DESIGN §`, "linked verbatim", `build/AGENTS.md`) | ✅ 0 |

## Open findings

None.

## History

- **2026-11-03 — the retired plugin and the skills direct-reference were still live.** Two files
  outside the harness's owned entries survived the copy-deployment switch: `plugins/env.js` (the
  cfg-era `shell.env` injector, auto-discovered from `~/.config/opencode/plugins/`) and the
  `skills` array in `opencode.json`, which pointed at `canonical/skills/`. The loaded skill text
  therefore kept its `{{env:...}}` slots instead of the baked paths. Both were parked
  (`state/parked/20261103-234356/`); skills now load from the deployed copies only.

- **2026-11-03 — device values are baked, the plugin is gone.** `$WORKSPACE` /
  `$WORK_AREA_DEFAULT` used to be injected at runtime by `plugins/env.js`; they are now
  written `{{env:...}}` and resolved during `harness build`, so the live copy needs no
  environment. (Supersedes the earlier "rendered `shell.env` plugin" fix below.)
- **2026-11-03 — Tier-1 order moved to `manifest.yaml`.** It used to be parsed out of the
  entry's numbered list, which rendered maintainer metadata into both prompts; the entry
  now carries only the Tier-2 on-demand list.
- **2026-11-02 — `/check-context` had no working measurement path on OpenCode** — it ran a
  built-in `/context` that does not exist. Now the command carries per-agent instructions
  and the OpenCode branch runs `context-usage.py` against the local API
  (`/api/session/active` → `/api/model` `limit.context`).
- **2026-11-02 — device default treated as "the current area"** — renamed to fallback-only
  semantics; routing is per task through `$WORKSPACE/scripts/area.py` (`areas.toml`).
- **2026-11-02 — doctor's soft dependency pointed at a path that does not exist** — the
  manifest now takes `${vars.paths.workspace}`, so the check follows the device override.

## Why no copy of the prompt here

`~/.config/opencode/AGENTS.md` is a copy of `build/opencode/AGENTS.md`. `build/` is
generated per device and gitignored (it carries this machine's absolute paths), so a
byte-exact copy under `tests/` would be a guaranteed-stale duplicate *and* would embed
device paths. Likewise a stored hash or byte count only describes the machine that wrote
it — it is unverifiable elsewhere and goes red on every legitimate content edit. The
durable record is therefore this audit plus the test that re-derives the artifact from
`canonical/` on each run.

## Regenerate

```powershell
python bin\harness\cli.py build
python bin\harness\cli.py deploy --agent opencode --apply --record
python -m pytest tests -q
```
