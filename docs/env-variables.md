# Environment Variables & Device-Bound Values

> Audit: 2026-10-23 (pre-commit sweep during config review); repo-rename sync 2026-10-27 (claude-config → agent-harness, `$CLAUDE_CONFIG` → `$CONFIG_REPO`); MCP registration row 2026-12-08
> Purpose: single reference for logical variables and where device/environment-bound values are allowed to live. Check this when adding any path, username, backend URL, or platform binary to a rule file.

## Logical Variables

| Variable | Defined in | Notes |
|----------|-----------|-------|
| `{{env:WORKSPACE}}` | this table | **Baked at build time** from `vars.yaml` + `state/vars.local.yaml`; the live copy contains the machine's absolute path, so content carries no runtime variable |
| `{{env:WORK_AREA_DEFAULT}}` | this table | **Baked at build time**; device-scoped default area for new artifacts. Env aliases accepted, in order: `WORK_AREA_DEFAULT`, `WORK_AREA` (older live claude settings; the committed variant templates export `WORK_AREA_DEFAULT`) |
| `{{home}}` | adapter `home_dir` | **Projected per agent at build time** (`~/.claude` / `~/.config/opencode`). Use it for runtime paths under the agent's own tree (cache files, scripts); deployed assets use `{{ref:<canonical-path>}}`, which the build verifies |
| ~~`$CONFIG_REPO`~~ | **retired 2026-11-03** | Content no longer references the repo: live is a copy of `build/`, and asset pointers use the `{{ref:<canonical-path>}}` slot, which the build resolves to this agent's own live path (or to a section name for inlined content). The env key is no longer injected; `paths.config_repo` in `vars.yaml` survives only for the settings axis |
| `$HOME` | system convention | no definition needed; use in bash, not in Read-tool paths |
| `$ARGUMENTS` | harness mechanism | command invocation arguments |

Usage counts are not tracked here — they drift on every reorganization; grep live when needed.

Derived path (convention, not a variable): projects area = `{{env:WORKSPACE}}/<area>/projects/` — the area is resolved through the workspace interface stated once in the `log` skill ("Log Location"); the convention is defined in `principles/memory/project-conventions.md`.

**Device values are baked, not injected (D10, 2026-11-03).** Canonical content writes `{{env:WORKSPACE}}` / `{{env:WORK_AREA_DEFAULT}}`; `harness build` resolves them into absolute paths, so the deployed copy needs no environment at all. `WORK_AREA_DEFAULT` has no universal fallback — a fresh device must resolve it at build time or the build fails. Because paths are baked, **`build/` is machine-specific**: it is generated per device (gitignored) and must never be copied to another machine.

**Resolution order per name (2026-11-04):** the process environment first — `WORKSPACE`, `WORK_AREA_DEFAULT`, or the legacy `WORK_AREA` name older live claude settings still export — then `vars.yaml` + `state/vars.local.yaml`. Blank values never win, so an exported-but-empty variable cannot blank a slot. Three guards make the choice visible instead of silent: `harness build` prints `device: … (env:WORK_AREA)` / `(vars.yaml(+local))`; the build fingerprint hashes the resolved values, so `deploy` refuses a tree baked under a different device value; and `doctor` fails a `WORK_AREA_DEFAULT` that is not a registered area in `<WORKSPACE>/areas.toml` (skipped, "unchecked", when the registry is absent — the workspace is a soft dependency). Why: until 2026-11-04 the local file was the only source, and the work machine silently baked the *home* machine's `personal` into 8 references across AGENTS.md and four memory/skill files.

**End state:** converge the live claude settings `env` and the workspace's `area.py` on `WORK_AREA_DEFAULT`, then drop the `WORK_AREA` alias — `area.py` reads only the canonical name today, so the alias only serves the build side.

Shell-layer fallback (`WORKSPACE="${WORKSPACE:-$HOME/github/workspace}"`) now remains only in `scripts/auto-session-log.sh` in this repo. Workspace workflow commands (the `workspace-*` group) use rendered `{{env:WORKSPACE}}` paths and do not depend on runtime `$WORKSPACE`. session-trace's site was retired 2026-10-27, and agent-tech/ai-news command sites moved to the workspace repo's `.claude/commands/` the same day.

## Legitimate Homes for Device/Environment-Bound Values

| Location | What lives there | Why |
|----------|-----------------|-------|
| this table | Path semantics + resolution mechanism | Single definition point for the indirection layer |
| `~/.claude/settings.json` `env` block | Read at build time when set (env-first, 2026-11-04). Older live files export `WORK_AREA` (accepted as an alias); the committed templates export `WORK_AREA_DEFAULT` | Device paths are baked into build artifacts now; the settings axis itself is unowned pending D6 |
| ~~`memory/web-search.md` Machine Notes~~ | **removed** — no such section is in `canonical/` | Per-agent tool facts live in `principles/entry.md` "Web Search Tool Chain", in an agent-conditional block |
| `adapters/claude/settings.{glm,kimi}.json` | Gateway variant templates (active one selected by `vars defaults.active_gateway`) | The templates ARE the adaptation documentation |
| `state/vars.local.yaml` (P2+) | Per-device overrides: `active_gateway`, `work_area_default`, path differences (incl. `zai_marketplace_dir`) | Machine-private by design (gitignored); going-forward replacement for the legacy deploy-config registry |
| ~~`state/rendered/<agent>/`~~ | **not used by `bin/harness`** — settings are not deployed by this engine | The path belonged to the retired `cfg` engine (DESIGN §10.3). The settings templates in `adapters/` document the intended axis |
| `~/.claude.json` (user scope) + `state/secrets.env` | MCP server registrations and their keys. The registrations are Claude-managed, never deployed; web-search-prime, web-reader, zread and zai-mcp-server carry their own keys outside this repo. `deepseek-search` is registered per device and reads `DEEPSEEK_API_KEY` at runtime from the KEY=VALUE file named by `DEEPSEEK_SECRETS_FILE` | The server script itself is a deployed asset, named in rule files through the `{{ref:scripts/deepseek_search_mcp.py}}` slot; registration and key stay device-side by decision (2026-12-07, `records/DECISION-2026-12-07-deepseek-search-mcp.md`) |
| ~~`~/.config/opencode/agent-env.json`~~ | **retired 2026-11-03** | Its only purpose was env injection for `$WORKSPACE`; with values baked into the artifacts, the file and the `shell.env` plugin are gone |
| ~~`.claude/skills/deploy-config/SKILL.md`~~ | Legacy device-default registry | Frozen in claude-config; not migrated to this repo |
| `records/MIGRATION-LOG*.md` | Historical machine values | History, by definition |

## Rule

Rule files use logical variables everywhere. A raw path / username / backend URL / platform-specific binary in any other rule file is a leak — fix to a slot: `{{env:NAME}}` for device values, `{{home}}` for the agent's own config root, `{{ref:<canonical-path>}}` for a deployed asset. Platform binaries may be enumerated per-platform (e.g., clipboard: `clip.exe` / `pbcopy` / `wl-copy`) rather than hardcoded to one.

Known leaks found & fixed in the 2026-10-23 audit: `commands/{ai-news,agent-tech}.md`, `skills/log/SKILL.md`, and `skills/help-commands` examples (all → `$WORKSPACE` or placeholders). `weekly-report` has since moved to the workspace repo (2026-11-05).
