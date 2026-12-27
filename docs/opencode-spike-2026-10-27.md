# OpenCode Spike — 2026-10-27

> **Status: historical record, marked 2026-12-26.** The record of a one-day investigation, kept as written. It was made for the first engine (`bin/cfg.py`), so its deployment conclusions are superseded; what it measured about OpenCode itself still stands as dated evidence. The current architecture is [ARCHITECTURE.md](../ARCHITECTURE.md).

> P1 spike per DESIGN.md §7 P1 / docs/handoff-2026-10-27.md. Purpose: validate P2 prerequisites — go subscription login, global `~/.config/opencode/AGENTS.md` loading, file-based commands global directory (DESIGN §8 #7).

## Environment

- opencode v2.1.4 (npm `@opencode/cli`, native Bun-bundled exe), Windows 11, git-bash
- Config dir confirmed via `opencode debug paths`: `~/.config/opencode` (also data/cache/state/log paths under `~/.local[/share]` and `~/.cache`)

## Results

### 1. Go subscription login — PASS

`opencode auth login` → OpenCode Console (browser OAuth). `opencode auth list` shows `OpenCode Console  Personal  stored`.

Model inventory (`opencode models`): two providers — `opencode-go/*` (subscription; incl. claude-haiku/opus/sonnet/fable, gpt-6*, glm-5.3*, kimi-k3.1-pro, qwen3.8-max, deepseek-v4*) and `opencode/*` (per-token).

**Gotcha — free-model training consent**: default model `iceman-contributor-free` (and other `*-free` tiers) rejects requests with `This Go model trains on request data. Allow paid endpoints that train on request data in your workspace's Privacy settings`. Workarounds: non-free go model (tested `opencode-go/claude-haiku-5-5`, `opencode-go/deepseek-v4.1-flash`), or flip the Console privacy setting (user data-policy decision). P2 adapter note: `opencode.jsonc.template` should not default to a `*-free` model.

### 2. Global AGENTS.md loading — PASS

Test: `~/.config/opencode/AGENTS.md` with unique marker `SPIKE-MARKER-7F3A`; from a neutral cwd (no AGENTS.md on the walk-up chain), `opencode run -m opencode-go/claude-haiku-5-5 "..."` returned the marker exactly.

Confirms DESIGN §4: OpenCode global entry = `~/.config/opencode/AGENTS.md`; deployment = link → `build/AGENTS.md`.

### 3. File-based commands global directory — PASS (closes DESIGN §8 #7)

- `opencode run "/spike-test"` does NOT expand slash commands — **run mode has no slash expansion; commands are a TUI feature**
- TUI (`opencode` in project dir, typed `/spike`): autocomplete listed ALL THREE fixtures — global `~/.config/opencode/commands/spike-test.md` (plural), global `~/.config/opencode/command/spike-singular.md` (singular), project `.opencode/commands/spike-proj.md`; executing `spike-test` returned the exact marker `SPIKE-CMD-MARKER-9B2C`

**Conclusion**: v2.1.4 accepts BOTH global spellings `command/` and `commands/` (plus project `.opencode/commands/`). Deployment target = `~/.config/opencode/commands/` (plural — v2-docs canonical; singular acceptance treated as compat bonus, not relied upon). Matches [v2 docs](https://opencode.ai/v2/docs/commands).

## P2 inputs derived

| Item | Value |
|---|---|
| Global AGENTS.md | `~/.config/opencode/AGENTS.md` (link → `build/AGENTS.md`) |
| Global commands dir | `~/.config/opencode/commands/` — per-file links from `canonical/commands/` |
| Default model | avoid `*-free` (training consent); go subscription covers claude/glm/kimi/gpt-6 tiers |
| Auth | login state (no provider/token rendering needed — DESIGN §10.1 note holds) |

Fixtures cleaned after verification (global AGENTS.md, both command dirs, temp spike dir).

## P2 addendum (2026-10-27, later same day)

- **Config documents merge**: `opencode debug config` discovers BOTH `opencode.json` and `opencode.jsonc` as document sources (probe test, temp file removed after); v2 docs state `skills` arrays combine across config files. Consequence: deployed `opencode.json` (skills direct-references) coexists with the skill-maintained `opencode.jsonc` (probe-models model-disabled flags) — no shadowing in either direction. Adapter settings dest stays `opencode.json`.
- **Global agents dirs**: both `agents/` and `agent/` accepted (same dual-spelling behavior as commands; verified via `opencode debug agents` listing fixtures from both). Deploy target: `agents/` (plural).
- **Skills path form**: `~` expansion inside config values unverified → rendered settings emit ABSOLUTE paths (cfg render expands at settings-render time; build/ stays path-independent per DESIGN §2). TUI smoke to confirm skills load.
- **T6 smoke additions** (2026-10-27): after real migrate, run probe-models in TUI through the deployed junction — junction-through-discovery is ⚠️ inferred (auto-discovery evidence is for a real dir); also validates the config-ref skills array vs dir-link dual mechanism in one pass.

## Superseded (2026-11-03)

Copy deployment (M7b) retired links, and `opencode.json` no longer carries a `skills` array:
skills are build copies discovered from `~/.config/opencode/skills/` (verified — `probe-models`
loads from the directory while absent from every config document). The "config-ref skills array
vs dir-link dual mechanism" bullets above describe the retired model, and keeping the array is
actively harmful: opencode then loads the unrendered canonical sources, `{{env:...}}` and all,
instead of the deployed copies. A stale `opencode.json` from 2026-10-31 was still doing exactly
that on this device until it was repaired.

