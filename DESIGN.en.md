# DESIGN — Agent 通用配置仓库方案 (English translation)

> **English translation of the historical design record.** The Chinese original
> ([DESIGN.md](DESIGN.md)) is the authoritative record, kept as written; where wording differs,
> the Chinese text governs. The status block, engine note and public-edition note below are
> reproduced verbatim from the original — they were written in English there already.

[中文原版（权威）](DESIGN.md) | English translation

> **Status: historical design record (Evolution), marked 2026-12-26.** This is the design of the
> first engine, first written in 2026-09 and last extended in 2026-12. It is kept as written: it is
> the record of how the harness evolved and of the reasoning behind decisions that still hold. It
> does **not** describe the current system. The current architecture is
> [ARCHITECTURE.md](ARCHITECTURE.md); the design ideas to read first are walked through in the
> [DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.md).
>
> | In the first engine | Today |
> |---|---|
> | Engine `bin/cfg.py` (`render`, `migrate`, `status`, `doctor`, `mem`) | `bin/harness/` (`build`, `doctor`, `deploy`, `status`, `diff`) |
> | Deployment by link / junction into the repo | Copy: live is a copy of `build/<agent>/` |
> | `build/` tracked in git, staleness by manifest hash | `build/` gitignored and machine-specific; freshness by the build fingerprint |
> | 16 commands when that engine was retired (2026-11-03), linked one by one | 14 commands, rendered and projected per agent |
> | 3 Tier-2 modules, each loaded through a skill | 6 Tier-2 modules: three through a skill, three through a pointer |
> | Agents: Claude, OpenCode, WorkBuddy (deferred) | Claude Code, OpenCode, Codex CLI, DeepSeek Harness |
>
> §7 is the phase plan of that engine. P1–P3 carry completion dates and P4–P5 carry none; the
> engine they were planned for has since been retired, so the table is no longer a roadmap.
> Everything below this note — the two notes that follow included — is kept as written.


> **Engine note (2026-11-03).** The content pipeline now lives in `bin/harness/` —
> `$CONFIG_REPO` is retired from content: live is a copy of `build/`, and asset pointers use
> `{{ref:<canonical-path>}}` (resolved per agent at build time, and it must resolve — an
> undeployed target fails the build). Device values (`$WORKSPACE`,
> `$WORK_AREA_DEFAULT`) are likewise written `{{env:...}}` and baked into `build/` — which makes
> `build/` machine-specific by design. Runtime paths under the agent's own tree are written
> `{{home}}` (projected to `~/.claude` or `~/.config/opencode`), so a shared command never
> hardcodes either root.
> `build` (canonical → build/), `diff` (build ↔ live), `deploy` (copy to live), `doctor`
> (content guardrails + build freshness). Four repo-harness skills drive it:
> `build-harness`, `review-harness`, `deploy-harness`, `sync-harness`.
> `bin/cfg.py` is retired and lives in the private archive, not in this publication; it is kept only for the
> settings-axis logic that was deliberately left out of the migration (D6). Every
> `cfg render|migrate|status` reference below is history, not the current CLI.
>
> **Public edition note (2026-12-25).** This repository is the public edition of a private
> development repo. `archive/` and `records/` (retired content; decision, review, deployment and
> migration records) are not published — references to them below resolve only in the private repo.
> The development repo carried a different name; it is written `agent-harness` throughout this
> edition. Its commit history is not part of this edition either, so commit hashes cited below
> resolve only there.

> Status: plan v3 (v2 plus the 2026-10-27 scope adjustments: workbuddy deferred, opencode on the
> go subscription, first release opencode-only); implementation starts at P1.
> Decision log:
> - New repository `weeform/agent-harness`, importing the full claude-config history (39 commits,
>   starting at `8dd9036`).
> - Compatibility targets = claude + opencode; workbuddy moved out (2026-10-27: its mechanism is
>   opaque; iterate against it when needed; the investigation findings are kept in §3).
> - 2026-10-27: repository reset to the design baseline — old snapshots cleared (git history
>   kept), the repo harness rebuilt per the vibe-scaffold agent-init conventions (the two-concept
>   boundary is in the root AGENTS.md). Until the claude-side migration completes, claude-config
>   remains the live source of truth.
> - MCP for the enterprise IM stays out of the repository (user decision, 2026-09).
> - Unified memory takes the "files first" route (A); the MCP route (B) is kept as a later
>   optional extension, see §5.

## 0. Goals (the user's six requirements)

1. Named agent → migrate only that agent's configuration (repo → local).
2. No agent named → migrate all by default.
3. Agent-independent content (skills, commands, memory, the working principles referenced by
   CLAUDE.md `@`, the 4 agents) is **shared as one true copy** by all agents (symlink / file
   reference; prefer referencing the config repo directly, no duplicate copies).
4. A **memory management tool** in the repository: view / edit / delete entries at any time.
5. **Extensible** when a new agent is added later.
6. On a brand-new device with only this repository, deployment completes **quickly and
   correctly**.

> **Scope boundary (2026-09-24 decision)**: profile-level configuration only. Judged by
> **physical location**: `~/.claude`, `~/.workbuddy`, `~/.config/opencode`, and this repo's
> `canonical/` are in scope; anything inside a project directory is out of scope (not considered
> this iteration). Project memory is included because it physically lives under
> `~/.claude/projects/`. The workspace is a peer data repository (an independent repo that backs
> itself up): not in scope, only a soft dependency (§9-1, §11).

## 1. Overall architecture: three separated layers

```text
┌─────────────────────────────────────────────────────┐
│ canonical/   ★ the single true content (agent-agnostic) │
│   principles+memory / skills / commands / agents bodies │
│   + third-party profile archive (external, deferred)    │
├─────────────────────────────────────────────────────┤
│ adapters/    one per agent (the only thing a new agent needs written) │
│   claude/  opencode/  workbuddy/  _template/         │
│   adapter.yaml + templates + frontmatter overlay     │
├─────────────────────────────────────────────────────┤
│ deploy       bin/cfg.py CLI: migrate/mem/status/...  │
│   canonical rendered/linked per adapter → local agent dirs │
└─────────────────────────────────────────────────────┘
```

> workbuddy adapter: kept in the design (§2, §6.2), implementation deferred indefinitely
> (2026-10-27, see the §3 status note).

## 2. Directory structure

```text
agent-harness/
├── bin/cfg.py                  # single-file Python CLI (stdlib + PyYAML; D1 2026-10-27)
├── manifest.yaml               # repo metadata: content inventory, agent inventory, schema version
├── DESIGN.md                   # this plan
├── canonical/                  # ★ the true content, stored exactly once
│   ├── principles/
│   │   ├── entry.md            # the rules part of the old CLAUDE.md (priority chain / yield rules / classification gate)
│   │   └── memory/             # 17 hand-written memory modules (the authoritative copies)
│   ├── external/
│   │   └── workbuddy/          # WorkBuddy memory directory, link straight to the target (Win=junction / mac=symlink)
│   │       └── <uuid>_memory.md#   (maintained by WorkBuddy; *.bak gitignored)
│   ├── skills/                 # 5 skills (protocol/knowledge only: investigation-protocol / log / subagent-delegation / todo / workflow-discipline)
│   ├── commands/               # 23 commands (incl. migrated overnight/probe-models/workspace*/company-git; agent-tech/ai-news moved to the workspace repo's `.claude/commands/`, 2026-10-27)
│   ├── agents/                 # 4 role agents: body + shared frontmatter (name/description)
│   ├── patterns/ schemas/ templates/ reference/ scripts/   # incl. auto-session-log.sh
│   └── mcp/                    # MCP templates (no source yet, evaluated at P3; the enterprise IM's MCP stays out)
├── adapters/
│   ├── _template/              # cfg add-agent scaffold
│   ├── claude/
│   │   ├── adapter.yaml        # P3 deploy contract: memory whole-directory link + skills explicit entries + commands/user/ + settings variants + thin-claude-md entry
│   │   ├── settings.{glm,kimi}.json  # gateway variant templates (${vars}/${secrets} rendered at deploy; hooks inlined; shared sections identical across variants — guarded by tests)
│   │   └── overlays/agents/    # claude-specific frontmatter (tools/model: opus)
│   ├── opencode/
│   │   ├── adapter.yaml
│   │   ├── opencode.json.template   # $schema + websearch (pure JSON, no comments: the artifact lands as opencode.json; skills are build-copied, not referenced here)
│   │   ├── cli.json.template
│   │   └── overlays/agents/         # mode/model specific fields
│   └── workbuddy/
│       ├── adapter.yaml
│       ├── settings.template.json
│       └── overlays/agents/         # permissionMode/skills/model specific fields
├── build/                      # rendered artifacts (committed + staleness detection)
│   ├── AGENTS.md               # principles + Tier-1 memory flattened in full (OpenCode global file, linked directly)
│   ├── AGENTS.slim.md          # ≤8KB core rules (WorkBuddy guidance cap)
│   └── {claude,opencode,workbuddy}/agents/*.md   # body + overlay merged
│       {claude,opencode,workbuddy}/commands/*.md # frontmatter keys trimmed per adapter + command-reference dialect projected
├── archive/                    # the old _retired (incl. retired skills/scripts) + deleted-memory archive; migration logs / REVIEW live in records/
│   └── memory/
├── state/                      # ★ this machine's state, gitignored
│   ├── deploy-manifest.json    # deployed-target hashes / expected links → drift detection
│   ├── secrets.env             # this machine's tokens, never committed
│   └── parked/                 # local originals replaced by links during migration (safety protocol, §6.4)
├── records/  README.md         # records = migration logs / REVIEW history (whole directory migrated from claude-config); README = rewritten at P5
└── .gitignore                  # state/, *.bak, settings.local.json, backup*/ etc.
```

**Build-artifact rule**: everything in `build/` must be **path-independent** (no absolute
paths), so it stays portable across platforms and devices; any artifact containing a repo
absolute path (the thin CLAUDE.md) is always **rendered on the target side at deploy time** and
never committed.

## 3. Three-agent compatibility findings (tested 2026-09)

> **Status (2026-10-27)**: workbuddy is out of the compatibility targets (its mechanism is
> opaque; iterate against it when needed). This chapter's findings are kept in full so a future
> workbuddy iteration can reuse them directly; the open test items in §8 #1/#2/#3/#6/#8 and
> §9-2, and the direct-link archive in §5-③, are suspended with it.

### 3.1 Decisive WorkBuddy evidence (decompiled app.asar)

```js
// workbuddy-server/src/prompts/user/sections/project-context-section.ts
var GUIDANCE_FILES = ["CODEBUDDY.md", ".codebuddy/CODEBUDDY.md", "AGENTS.md"];
var MAX_GUIDANCE_CHARS = 8e3;   // instruction-file injection cap: 8000 chars
```

WorkBuddy = a close relative of Claude Code (embeds the CodeBuddy Code engine); its skills
format is identical to Claude's (down to the same migration marker files).

### 3.2 Configuration compatibility matrix

| Config type | Claude | OpenCode | WorkBuddy | Shared conclusion |
|---|---|---|---|---|
| Skills (5) | `~/.claude/skills` | config `skills` referencing repo paths directly | `~/.workbuddy/skills`, same SKILL.md format | ✅ single files shared with zero changes |
| Commands (23) | `~/.claude/commands` | file-based commands directory (#7 tested; take `commands/`) | `~/.codebuddy/commands` (**user-level untested #1**) | ✅ single files shared (frontmatter keys are additive) |
| Agents (4) | `tools:`/`model:` | `mode:`/`model:` | `name/description/tools/model` isomorphic + additive `permissionMode/skills` | ✅ bodies shared + per-agent overlay render |
| Working principles + memory | CLAUDE.md `@import` (**cross-directory untested #4**) | only reads AGENTS.md: global `~/.config/opencode/AGENTS.md` ✅ (the `instructions` config = ineffective, disabled) | project-level CODEBUDDY.md/AGENTS.md (8KB cap); user-level entry **untested #2** | ⚠️ renderer needs multiple entries (§4) |
| settings / gateway | settings.json | opencode.json (+ runtime opencode.jsonc, maintained by /user:probe-models) | its own settings.json | separate templates, tokens never committed |
| MCP | mcp config | `opencode.jsonc mcp` | mcp-approvals / plugins | the enterprise IM's MCP stays out (decision) |
| Hooks | settings hooks | needs a plugin | plugin hooks | optional per adapter |
| Plugin ecosystem | marketplace + markdown | JS plugins | its own marketplace | ❌ mutually incompatible; the only common extension point is **MCP** |

### 3.3 Automatic-memory mechanism matrix

| | Claude | OpenCode | WorkBuddy |
|---|---|---|---|
| Present? | ✅ built in | ❌ none native (issue #16077 open; plugin optional) | ✅ built in |
| Shape | multiple files + `MEMORY.md` index (each entry carries `originSessionId`) | only session transcripts (`opencode.db` SQLite) | monolithic `User Memory Profile` (35KB, Version increments, rewritten whole + `.bak`) + user-level `MEMORY.md` |
| State on this machine | 7 projects, 10 entries (still updated as of 09-23) | none | `<uuid>_memory.md` V38 + a 2KB MEMORY.md |
| Backup strategy | **write straight through, zero sync** | nothing to back up | **directory-level link straight through, zero sync**; fallback: one-way harvest export |

### 3.4 Design constraints derived from the investigation

1. **8KB cap** → `AGENTS.slim.md` (entries entering slim are selected in the priority order
   defined by entry.md; the rule is generated deterministically, preventing full/slim drift).
2. **Link per item, not whole-directory replacement** (skills/commands/agents directories mix in
   agent-installed content, such as WorkBuddy's 6 marketplace skills); exception:
   `~/.claude/memory` and `~/.workbuddy/memory` are **whole-directory authoritative copies**
   (claude's hand-written originals / workbuddy's exclusive write target) and may be
   **linked whole-directory** — `mode: link` is resolved per platform by the engine
   (Windows=junction, macOS=symlink); an adapter never hardcodes junction. Prerequisite: that
   directory must contain no conditional blocks (see §10.3 — conditional blocks need rendering;
   a whole-directory link would leak the other branch verbatim).
3. **Identity files such as `~/.workbuddy/MEMORY.md` are never deployed as placeholders** — only
   harvest snapshots (WorkBuddy is the writer).
4. **Agent-produced content does not flow back into the repo**: with per-item links, an agent's
   newly created skills/commands land in the local real directories (outside the manifest),
   naturally isolated from the repo.

## 4. Sharing strategy (requirement 3)

| Content | Authoritative location | Claude | OpenCode | WorkBuddy |
|---|---|---|---|---|
| Hand-written memory, 14 files | `canonical/principles/memory/` | whole-directory link `~/.claude/memory` + thin CLAUDE.md (rendered at deploy; `@` references point at the repo) | flattened into `build/AGENTS.md` | flattened into `AGENTS.slim.md` (project-level) |
| principles entry | `canonical/principles/entry.md` | same | same | same (≤8KB) |
| WorkBuddy profile | `canonical/external/workbuddy/` | not consumed | not consumed | `~/.workbuddy/memory` whole-directory link straight through |
| skills 5 | `canonical/skills/` | item-by-item link `~/.claude/skills/<name>` | config `skills` referencing repo paths directly | item-by-item link `~/.workbuddy/skills/<name>` |
| commands 23 | `canonical/commands/` | item-by-item link `~/.claude/commands/<name>` | rendered artifacts linked item-by-item from `build/opencode/commands/` (#7) | item-by-item link `~/.codebuddy/commands/<name>` (#1) |
| agents 4 | `canonical/agents/` | link → `build/claude/agents` | link → `build/opencode/agents` | link → `build/workbuddy/agents` |
| patterns/templates/scripts | `canonical/` | `$CONFIG_REPO` environment-variable reference | `$CONFIG_REPO` path references (commands read supporting assets directly) | project-level references |

**OpenCode entry point (verified)**: the global `~/.config/opencode/AGENTS.md` is loaded
first, then the AGENTS.md chain upward through the workspace → deployment =
`link ~/.config/opencode/AGENTS.md → build/AGENTS.md`. ⚠️ The `instructions` config field is
disabled (V2 accepts it but it has no effect).

**Link platform resolution (`mode: link`, never hardcoding junction)**:

```text
mode: link  →  resolved at runtime:
   win32:     junction (no privileges needed) > symlink (developer mode) > copy+hash fallback
   darwin/lnx: symlink (no privileges needed; ln -s / os.symlink work directly)
```

- All deployment links are created outside the repo (local agent dirs → inside the repo); within
  what cfg manages the repo holds no symlinks → a plain `git clone` needs nothing
  (`core.symlinks` irrelevant). Exception: the repo harness's own `.claude/skills` symlink
  (integrity check in P4 doctor).
- `cfg doctor` prints the strategy chosen on this machine; `state/deploy-manifest.json` records
  the **expected link** and the actual implementation; `cfg status` detects drift (hash for
  copy-class, target existence for link-class).

## 5. Unified memory management (route A; B kept as an extension)

### 5.1 Three kinds of memory, one entry point

| | Source | Mechanism | Day-to-day maintenance |
|---|---|---|---|
| ① hand-written memory | you | authoritative copies in `canonical/principles/memory/`, read by all three through the instruction pipeline (§4) | normal editing (`cfg mem`) |
| ③ WorkBuddy profile | WorkBuddy sessions | `~/.workbuddy/memory` whole-directory link straight through (Win=junction, mac=symlink) | git commits only (relaxed cadence, `*.bak` ignored) |
| Distilled consolidation | you (human decision) | `cfg mem import-auto` distills entries from ②③ worth keeping into ① | human judgment (the one permanently manual step) |

**Reading** for all three is solved by the instruction pipeline (no plugins, no services);
**writing** has a separate exit per source. OpenCode has no native write end; route B arrives
when needed.

### 5.2 The cfg mem commands (requirement 4)

```text
cfg mem list [--all]               # unified view of ①+②+③ (--all includes automatic memory); id = file#slug
cfg mem show <id>
cfg mem edit <file>                # opens $EDITOR
cfg mem add --to <file> "body"     # append an entry
cfg mem add --file <name>          # new module + automatic entry @import registration
cfg mem rm <id>                    # moved into archive/memory/ (tombstone)
cfg mem mv <id> --to <file>
cfg mem import-auto <id>           # ②③ → ① distillation (human decision)
cfg mem harvest                    # snapshot ③ (and ② as fallback) + git commit prompt; hooked into cfg status/bootstrap
```

After any ① change, automatically: re-render `build/AGENTS.md` (`AGENTS.slim.md` deferred with
workbuddy, see §7) + sync the entry `@import` list + prompt to commit (or `--commit`). Git
history is the version management.

### 5.3 Route B (reserved, not this iteration)

If "save one sentence from an OpenCode/WorkBuddy session into the unified memory" is ever
needed: add an MCP server with a **file backend** (it can be `cfg mem serve-mcp`; storage stays
markdown in the repo), and add one entry pointing at it in each agent's MCP configuration —
storage and version management unchanged, no architecture change. All three support MCP, the
only common extension point (the plugin ecosystems are mutually incompatible).

## 6. CLI design

### 6.1 Migration (requirements 1 + 2)

```text
cfg migrate [agent...]        # no args = all; named = subset. Idempotent, re-runnable
cfg status                    # per agent: ✓ synced / ⚠ drift / ✗ not deployed / missing token; also a mem-harvest reminder
cfg doctor                    # python / link capability / paths / agent detection
cfg bootstrap                 # one command on a fresh device (see 6.3)
cfg add-agent <id>            # _template scaffold (requirement 5)
```

Single-agent flow: `detect → render → link → settings (missing token → interactive, writes state/secrets.env) → verify`.

> The default set (no args / all) = the enabled adapters in the manifest; a deferred adapter
> (workbuddy) stays in the repository but is excluded by default, deployed only when named
> explicitly (2026-10-27, §3 note).

### 6.2 The adapter.yaml contract

```yaml
id: gemini
name: Gemini CLI
detect:  { cmd: "gemini --version" }
install: "npm install -g @google/gemini-cli"
targets:
  - { src: canonical/skills/log, dest: "~/.gemini/skills/log", mode: link }   # link = resolved per platform
  - { src: build/AGENTS.md, dest: "~/.gemini/AGENTS.md", mode: link }
entry:  { renderer: flat-agents-md }        # shared renderers: flat-agents-md / thin-claude-md / agent-frontmatter
settings: { template: settings.template.json, dest: "~/.gemini/settings.json", secrets: [GEMINI_API_KEY] }
        # a single mapping = one deploy-time-rendered file; it can also be a list (one agent deploying
        # several, like opencode's opencode.json + agent-env.json). Rendered output lands in
        # state/rendered/<agent>/, never in build/.
verify: "gemini --version"
```

### 6.3 bootstrap (requirement 6)

```text
git clone git@github.com:weeform/agent-harness.git ~/github/weeform/agent-harness
cd ~/github/weeform/agent-harness && python bin/cfg.py bootstrap
```

`doctor` → `detect` (installed-agent scan, `--install` optional) → `migrate --all` → secrets
interactive (writes `state/secrets.env` + renders each agent's local live configuration,
gitignored) → per-adapter `verify` smoke test → summary table. Idempotent throughout; `state/`
is machine-private, so multiple devices do not conflict; content changes go through git.

### 6.4 Migration safety protocol (the key to moving from "backup repo" to "repo is live")

Deployment is a **destructive step** (it replaces local real directories with links), so
existing targets must be handled in grades:

```text
Target exists:
  ① content matches the canonical hash    → safe: the original moves into state/parked/, replaced in place by a link
  ② content differs (local edits)         → refuse silent overwrite: show a diff; --merge (item-by-item) or handle by hand
  ③ target not in the manifest (agent-produced) → leave it alone, stays local (see §3.4-4)
Before any deletion, the original always goes into state/parked/ first (never physically deleted)
```

Corollary: once links exist, an agent writing through a link into canonical shows up directly
as a **dirty git tree** — `cfg status` must explicitly report "who changed what" and prompt for
timely commits (this is a feature: changes enter the repository naturally; the risk is held by
status).

### 6.5 Secrets rules

- Everything in the repo is token-stripped templates (the settings gateway variants are included
  in `adapters/claude/`, with a diff note — fixing a historical gap).
- Real tokens live only in `state/secrets.env` (gitignored); live configuration (e.g.
  `~/.claude/settings.json`) is generated on the target side by cfg rendering template +
  secrets, never committed.
- Inheriting the existing convention: when adapting a machine, write back token-stripped;
  secrets are never committed.

## 7. Implementation phases

> **2026-10-27 re-ordering**: first release opencode-only — validate the whole
> canonical/adapters/build/cfg chain on opencode (go subscription) first; the Claude side keeps
> its existing `~/.claude` during the transition (claude-config frozen to maintenance only) and
> migrates at P3. workbuddy deferred indefinitely (§3 note), and the slim renderer (its only
> consumer) with it.
>
> **Status-maintenance rule**: when a phase completes, append "（completed YYYY-MM-DD）" after its
> name; the current phase is the first row without that mark. This is the single source of phase
> status — do not write "current progress" anywhere else.

| Phase | Content | Acceptance |
|---|---|---|
| **P1** (completed 2026-10-27) | directory skeleton + `git mv` migration (memory→canonical/principles, _retired→archive, settings.template→adapters/claude with variants, scripts→canonical, auto-session-log.sh→canonical+hooks template) + `.gitignore` update + **create `vars.yaml` (§10) and fix the stale paths in `memory/identity.md` (`$CLAUDE_CONFIG=~/github/weeform/claude-config` → `$CONFIG_REPO=~/github/agent-harness`)** | files in place, history traceable; variable table in place |
| **P2** (completed 2026-10-27) | `cfg.py` (migrate/status/doctor/mem core + **vars/secrets rendering (§10.3)**) + **opencode adapter (go subscription: no provider/token rendering; the providers section of `opencode.json.template` demoted to optional; uncommented and renamed 2026-10-30)** + safety protocol 6.4 | opencode deployment status all green; canonical live through adapter render/link; global commands directory tested (#7) |
| **P3** (deploy chain completed 2026-11-02; the `cfg mem` write side still open) | **claude adapter** (claude side migrates from claude-config; the skills target requires an explicit entry list, whole-directory glob forbidden); **memory deployment form = whole-directory link** (`~/.claude/memory` → `canonical/principles/memory/`, `mode: link`: Win=junction / mac=symlink) + thin `~/.claude/CLAUDE.md` (the 11 `@import ./memory/*.md` paths unchanged); **prerequisite**: move the Search Priority conditional block of `web-search.md` into `entry.md` (the memory directory must hold no conditional blocks, or a whole-directory link reads the other branch verbatim into claude); **the cfg mem write side** (edit/add/rm/mv/import-auto/harvest, §5.2 — P2 shipped only the read-only list/show); complete pilot #4 | deployment result equivalent to the current `~/.claude` (status all green); settings rendered from vars.yaml + secrets.env |
| **P4** | bootstrap + add-agent + rollback (§9-16) + contract documentation + workspace soft-dependency check; **doctor gains: integrity check of the in-repo `.claude/skills` symlink (on a Windows clone without symlink support it degrades into a plain text file and must be rebuilt)** | new-device rehearsal passes |
| **P5** | archive the old claude-config, point the claude-migrate skill at the new flow, rewrite the README (the repository's positioning has changed) | old repo marked archived (depends on P3 completing) |

## 8. Open test list (pilots)

| # | Item | Impact | Fallback |
|---|---|---|---|
| 1 | Whether WorkBuddy desktop honors user-level `~/.codebuddy/commands` and `~/.codebuddy/agents` | commands/agents unusable at user level for WB | project-level `.codebuddy/` deployment |
| 2 | WorkBuddy's user-level guidance entry (or project-level only) | user-level principles cannot reach WB | rely on the project entry (§9-1) |
| 3 | 8KB cap: per file or total | slim splitting strategy | the slim renderer |
| 4 | Claude thin CLAUDE.md `@import` pointing across directories at the repo | user-level principles cannot reach Claude | copy+hash tracking (the file is tiny) |
| 6 | WorkBuddy's tolerance of a whole-directory link over its memory directory (Windows=junction / mac=symlink) — does it validate or restore the directory | ③ switches to harvest | copy + `cfg mem harvest` |
| 7 | ✅ The exact name/location of OpenCode's global file-based commands directory (closed by testing 2026-10-27: both global `command/` and `commands/` work; the deploy target takes `commands/`; `opencode run` does not expand slash commands, the TUI does. Details in `docs/opencode-spike-2026-10-27.md`) | the commands deploy target | item-by-item link into the correct directory |
| 8 | Whether WorkBuddy's `CODEBUDDY.md` supports `@import` (official examples hint yes) | whether slim can become thin+@import (avoiding the 8KB truncation) | use the truncated slim |

## 9. Identified gaps / omissions (review conclusions)

### Must add (scheduled)

1. **Project-level configuration excluded this iteration** (decided 2026-09-24): profile level
   only; nothing inside a project directory is considered (including the workspace's
   AGENTS.md/.claude and per-project configuration). The project-level story (`cfg
   link-project`, workspace as the first pilot) waits for a future design. The workspace is
   classed as a peer data repository: not included, not copied, only declared as a manifest soft
   dependency + a bootstrap check reminder.
2. **WorkBuddy identity-file backup scope**: `SOUL.md/IDENTITY.md/USER.md/MEMORY.md` are
   WB-specific persona/memory, entirely absent from the original plan → at minimum include them
   in the harvest snapshot (`canonical/external/workbuddy/`); whether to also link waits on #2.
3. **Make hooks/scripts ownership explicit**: `auto-session-log.sh` + the SessionEnd hook
   template go into canonical/scripts + the claude adapter (scheduled into P1).
4. **Token-stripped backup of the settings variants** (a historical pending fix) resolved with
   P1.

### Unreasonable / risky points to watch (dispositions given)

5. **The risk of the repo's inverted role**: once "backup, read-only" becomes "live is the
   repo", any write through a link pollutes the working tree directly → §6.4 safety protocol +
   explicit status reporting; but this requires `cfg status` to become a frequent habit, or the
   dirty tree accumulates. Optional mitigation: condense `cfg status` output to a one-line
   summary.
6. **full/slim dual-artifact drift**: the WorkBuddy 8KB truncation means WB receives less
   memory than Claude — the inequality is a factual constraint, but slim must be generated by a
   **deterministic priority rule** (defined in entry.md), or the two copies slowly diverge.
   Written into §3.4-1.
7. **The dilemma of committing `build/` vs generating it**: committed = faster bootstrap,
   readable diffs, but staleness risk → record input hashes in the manifest and detect
   staleness via `cfg status`; not committed = the first run depends on rendering. Chose:
   committed + staleness detection.
8. **Inconsistent rules between whole-directory and per-item links** (memory whole-directory,
   skills per-item) → made explicit as "exclusive directories link whole, mixed directories link
   per item" (§3.4-2) — not an arbitrary choice.
9. **The `mode` field once hardcoded junction (a Windows-centric view)** → changed to
   `mode: link` with platform resolution, so a mac machine needs zero configuration (§4).
10. **OpenCode's `instructions` config is a trap** (accepted but ineffective) → the adapter
    template marks it disabled, and the entry point uses the global AGENTS.md (verified
    supported).

### Omissions on levels not yet thought of (newly identified this round, pending decision/scheduling)

11. **Runtime data has no declared boundary**: `history.jsonl`, `projects/*.jsonl` transcripts,
    `opencode.db`, file-history, tasks, shell-snapshots — the plan never said "back up" or
    "explicitly exclude". Recommendation: **explicitly exclude** (large, contains sensitive
    conversations, not configuration), stated in the README scope declaration; archival, if
    wanted, goes through the log / external tools.
12. **Multi-account / UUID drift**: WorkBuddy's `<uuid>_memory.md` changes filename with the
    account; Claude's `projects/<slug>` depends on `CLAUDE_CODE_PROJECT_DIR_NAME` for its slug
    rule across machines — the repository will accumulate files from multiple sources, and
    `cfg mem list --all` must label each by source so they are not mistaken for duplicates.
13. **Windows case-insensitivity + git `core.ignorecase`**: renaming skill/command directory
    names across platforms (Win↔Mac) can produce bizarre diffs; the convention is all-lowercase
    hyphenated directory names inside canonical.
14. **The concurrent-write window**: if `git add` runs while Claude is writing ② directly and
    WorkBuddy ③ directly, it may catch a half-written state. Mitigation: read size/checksum
    twice before a harvest commit, or snapshot only while the agent is idle (implementation
    detail, P3).
15. **Evolution of the contract itself**: when the `adapter.yaml` schema version changes, how
    do old adapters stay compatible → `manifest.yaml` already carries a schema-version field;
    write the migration rules into the P4 documentation.
16. **No rollback capability**: `cfg migrate` has a safety protocol but no `cfg rollback
    <agent>` (restore a link to the original content in state/parked). Irrelevant on a new
    device, but a mistaken deploy on this machine needs an exit → recommend adding at P4 (the
    data is all in parked; the implementation is cheap).
17. **Settings-plan fidelity of dry-run**: `migrate --dry-run`'s settings plan reads the
    existing `state/rendered/<agent>/*` on disk (this run's render has not landed) → the plan
    may be stale (2026-10-27 cfg.py code review, L1).
18. **park boundary**: parking twice to the same dest within the same second raises
    FileExistsError; a cross-volume park goes copy+delete (the original has already landed fully
    in parked). A theoretical edge under this machine's layout (2026-10-27 code review, L5).
19. **Always-on size (review I6, unscheduled)**: `build/AGENTS.md` is now 44,334 B (≈11.1k
    tokens at bytes/4; byte count measured 2026-11-01), paid by every opencode session. **"~50KB"
    is a user-set approximate cap, untested and without a platform basis** — `docs/dependency-map.md`
    and the review checklist treat it as a reference line, a convention rather than a
    measurement. To do: ① measure real tokens per module (bytes ≠ tokens; mixed Chinese/English
    diverges widely); ② set a defensible cap (or confirm 50KB suffices); ③ sink content that is
    "naturally loadable on demand" into Tier-2/skills — candidates: `quality-assurance` (5.6K,
    review templates / process detail) and the device table of `identity` (`session-protocol` is
    done: 7.2K → 3.7K, 2026-11-01); ④ when sinking, update the `entry.md` registry, the skill
    mapping in `subagents`, and the review checklist in the same pass. Trigger: next review, or
    exceeding 55KB. Acceptance: the cap has a written basis, and after sinking the rules are not
    duplicated (Tier-1 keeps only the trigger point + pointer).

## 10. Variable management (two files + one consumption rule)

> Principle: **shared files are always token-stripped; real keys are always gitignored**;
> variables are managed by "how they are consumed", not stuffed into one big file.
> Key constraint: link-deployed files (skills/memory) are read directly by the agent at runtime,
> and cfg **cannot and must not** substitute variables in them (rendering = copying = destroying
> the single authoritative copy); only template-like files go through deploy-time rendering.
> **Exception: commands** — a command is naturally a per-agent artifact (frontmatter key set and
> invocation syntax both vary per agent), so after P2 it becomes "rendered artifact + link to
> build" (see "command references" below).

### 10.1 Variable inventory (collected across the repo, 2026-09)

**A. Keys (never enter shared files; reference names in vars.yaml `gateways.*.token`)**:
glm/bigmodel (settings.glm.json; coding plan vs API key to be confirmed), kimi
(settings.kimi.json, variant added 2026-10), the live settings files themselves.

**B. Gateways / models (2026-09 snapshot: maintained redundantly across three agents, the
clearest case for centralization; current variants follow vars.yaml `gateways` — glm/kimi; for
glm, coding plan vs API key to be confirmed)**:

| Variable group | Value | Current problem |
|---|---|---|
| bigmodel gateway | `https://open.bigmodel.cn/api/anthropic` + `glm-5.3-flash[1m]`/`glm-5.3` | only in live settings, no template |
| GLM_coding_plan | a third variant | local only |
| active variant | a machine / budget decision | declared nowhere |

> **opencode-go (2026-10-27)**: on the opencode side models go through the official go
> subscription (login state, not file variables) and consume no gateway profile — the gateway
> variants above are rendered only by the claude adapter; the providers section of
> `adapters/opencode/opencode.json.template` is demoted to optional (enabled only when bringing
> your own gateway; uncommented and renamed 2026-10-30, the artifact is pure JSON).
> **Agent models (2026-10-31, S8)**: the sole source of the 4 opencode agents' `model` is
> `vars.yaml models.opencode.<agent>`; the overlay writes only
> `${vars.models.opencode.<agent>}`, resolved at render time (an unknown reference is an
> error). Availability is tested live by `/user:probe-models` (subscription/region dependent);
> changing a model touches only vars.yaml. The other provider, `opencode` (pay-as-you-go
> balance), is a separate billing system from the go subscription; when the balance runs out
> the probe reports skip, not disabled.

**C. Paths / locations**: `$CONFIG_REPO` = the running checkout (derived by `cfg render`; the
clone path is unconstrained; identity.md already synced), `$WORKSPACE=~/github/weeform/workspace`
(several workspace-semantic capabilities soft-depend on it), session-log landing spot
`workspace/logs/sessions/`, `~/.claude/{cache,logs}` (must be pre-created and declared), clone
search locations `C:/Repos|C:/src|`/`C:/git` (hardcoded in review-pr, a cleanup item), legacy Mac
paths (`TMPDIR=/tmp/<user>_claude` etc., cleanup items).

**D. Identity**: dual-track git (personal vs company; company-git switches per repo), the
WorkBuddy uuid (identification only, not managed).

**Not variables** (not extracted): permissions allowlists, hooks wiring, theme, frontmatter —
configuration substance, not environment values.

### 10.2 File layout

```text
agent-harness/
├── vars.yaml                # ① [committed] the shared non-secret variable table (the only shared source)
│   ├── gateways:            #   gateway profiles: base_url + model mapping + token reference name (no values)
│   │   ├── glm:      { base_url, models:{…}, token: GLM_TOKEN }
│   │   └── kimi:    { base_url, models:{…}, token: KIMI_TOKEN }
│   ├── defaults: { active_gateway: glm }       # overridable by local
│   ├── models: { opencode: { architect, engineer, pm, researcher } }   # opencode agent models (subscription models, not gateway profiles)
│   ├── paths: { config_repo(engine-derived, see §10.3), workspace, session_logs, cache_dirs, clone_search_dirs, work_area_default(device local only) }
│   └── identity: { personal:{…}, company:{…} }
│
└── state/                   # ②③ [gitignored] machine-private
    ├── secrets.env          #   KEY=VALUE: gateway tokens (the only place keys live)
    ├── vars.local.yaml      #   machine overrides: active_gateway, path differences (Mac); currently an empty slot
    ├── rendered/<agent>/    #   deploy-time rendered artifacts (the settings: entries): device values live here, never in build/
    └── deploy-manifest.json #   rendered-input hashes + per-target deploy records (the basis of the §6.4 safety protocol)
```

### 10.3 Consumption rules (three)

| Consumption | Applies to | How variables are used |
|---|---|---|
| **Deploy-time rendering** | template-like: `settings*.template.json`, `opencode.json.template`, hooks | cfg substitutes `${vars.…}` + `${secrets.…}` → the target-side live file (not committed). Keys come only from secrets.env; gateways/models only from vars.yaml |
| **Convention-fixed values** | link-class: skills/memory (read directly at runtime, cannot be rendered); commands are the exception and go through rendered artifacts (see "command references") | write only the conventioned paths (`~` layout, identical on all machines); vars.yaml is the authoritative documentation for these and agents may read it directly. Only a genuine device divergence introduces an OS environment variable (the trigger is explicit; none pre-built) |
| **Do not copy; point at the source** | in-workspace project reference addresses (`~/github/<org>/<project>` etc.) | the single source stays on the workspace's project card (the data repo manages itself); agent-harness records only `paths.workspace` + the manifest soft-dependency list. Copying = two authoritative copies |

`paths.config_repo` is an **engine-derived value**: `cfg render` fills
`${vars.paths.config_repo}` from the checkout containing the running `bin/cfg.py` (the
`CONFIG_REPO` environment variable applies only when it points at a real checkout), so any
clone path is naturally correct and no device override is needed.

**Agent conditional blocks (added at P2; a mechanism, not a variable)**: single-agent passages
in canonical sources are wrapped in `<!-- agent:NAME --> … <!-- /agent -->`; cfg render keeps or
removes them per the artifact's target agent (build/AGENTS.md per opencode; agents overlay
rendering per the corresponding adapter). Unpaired / nested / near-miss markers are render-time
errors. Constraint: **conditional blocks are allowed only in files consumed by render**;
files read directly at runtime through links (skills, and commands before P-B) must not carry
them — a memory module containing a conditional block must not be raw-linked on the claude side
at P3; it must consume a rendered variant. The marker is matched as a whole line exactly and
code fences are not recognized — a file consumed by render must not display the marker syntax
verbatim inside a code block. First use case: the Web Search tool chain (then in
`memory/web-search.md`, now in `principles/entry.md` and `agents/researcher.md`;
claude=`WebSearch` + `WebFetch` (with `skipWebFetchPreflight` set) with the `web-reader` MCP as
fallback; opencode=webfetch available / websearch depending on tier).

**Command references (2026-10-30 decision: a canonical dialect + three-zone rules)**

- **Canonical dialect**: `/user:<id>` in canonical is the **canonical command reference**, not
  Claude's surface syntax. `<id>` must equal the stem of `canonical/commands/<id>.md` (16 at
  the time; references and files verified one-to-one). Validated at render time; an unregistered
  id, or a target adapter that declares no syntax, is a **hard error** (fail closed — silently
  keeping a broken instruction is not allowed).
- **Projection**: the adapter declares the surface form with `commands.syntax`
  (`claude=/user:{id}`, `opencode=/{id}`); the renderer projects only on **rendered surfaces**.
  Rendered-surface source text is therefore unchanged; the command syntax has one source of
  truth (the adapter), and the engine embeds no agent knowledge.
- **Three-zone rules** (determined by how a file is consumed, not by its file type):

  | Zone | Files | Command-syntax policy |
  |---|---|---|
  | **Z1 rendered** | `memory/*` (→ `build/AGENTS.md`), `commands/*` (→ `build/<agent>/commands/`), `agents/*` | canonical references allowed, projected by the renderer; rewritten inside code blocks too; to preserve a literal syntax use an `<!-- agent:NAME -->` conditional block, no escape syntax is introduced |
  | **Z2 read-direct** | `skills/*` (settings-referenced or linked) | **forbidden** to carry any command syntax (including the canonical dialect) — use syntax-free wording ("the standup command") |
  | **Z3 verbatim** | `templates/` `reference/` `patterns/` `schemas/` `scripts/` (read verbatim by commands or copied into artifacts) | forbidden the same way; writing it there leaks it as a broken instruction |

- **Invocability is an independent axis (P-D landed)**: projection solves "how it is called",
  not "whether the model may call it". Canonical key `model-invocable: false` (the Claude-era
  `disable-model-invocation: true` is still accepted as an alias); at the time 12 commands were
  user-only, with `check-context`/`consult` model-invocable by default. Per-agent projection:
  claude → `disable-model-invocation: true` (mapped in the adapter at P3); opencode → dropped
  (commands only expand in the TUI, the model has no invocation entry, so the intent is met by
  construction).
  Model-facing text (the `build/AGENTS.md` entry + Tier-1 memory) that "imperatively points at a
  user-only command" without mentioning the user in the sentence is a **hard error** at render
  time (with file:line); it must be rewritten as "ask the user to run …". The scope is
  deliberately limited to AGENTS.md input: command bodies mix model-facing steps with
  user-facing output and usage text (like `Run: /user:commit`), and applying the same rule there
  would misfire massively.
- **Settings artifact format (S4)**: `adapters/opencode/opencode.json.template` is **pure JSON
  (no comments)**, landing as `~/.config/opencode/opencode.json`. The runtime file that needs
  comments (`opencode.jsonc`, maintained by `/user:probe-models`) is a different file, and
  deployment does not overwrite it.
- **Environment-variable injection (2026-10-31; corrected 2026-11-01 / 11-02)**: one set of
  semantic names, two injection mechanisms, one data source (`vars.yaml` +
  `state/vars.local.yaml`). claude goes through the `env` block of `~/.claude/settings.json`;
  opencode has **no config-level env** and goes through a `shell.env` plugin. The plugin itself
  (`adapters/opencode/plugins/env.js.template` → `build/opencode/plugins/env.js` → copy-deployed
  to `~/.config/opencode/plugins/`) **contains no device values**; at runtime it reads
  `~/.config/opencode/agent-env.json`, and that JSON is rendered at deploy time by the
  `settings:` entry into `state/rendered/` (gitignored) then copied to dest. **Lesson**: an
  earlier version rendered `${vars.paths.workspace}` directly into build artifacts, causing two
  problems — (a) `vars.yaml`'s `~/...` defaults landed in the artifact unexpanded (only the end
  of `render_settings_text` does `QUOTED_HOME` expansion; `substitute_vars` does not), and `~`
  does not expand inside shell quotes, so the injected path was a dead value; (b) artifacts
  differed per machine, dirtying the workspace on every render. Rule: **committed `build/`
  artifacts must be device-neutral**; device values appear only in `state/rendered/`. That rule
  sits at the build render entry (`substitute_build`), **not in the generic substitution
  primitive `substitute_vars`** — the primitive serves both settings rendering and `cfg doctor`
  path resolution, where `~/` is legal in both; an early version made the guard a
  "default-strict" switch on the primitive, which crashed doctor (exit 2, 2026-11-02) on
  machines keeping the `~/` defaults. `settings:` supports a single mapping or a list (one
  agent may deploy several deploy-time-rendered files). The injected variables are
  `CONFIG_REPO` / `WORKSPACE` / `WORK_AREA_DEFAULT`; they affect only the shell execution
  environment — the model still obtains values by `echo` per identity's rules, never by
  "guessing paths".
- **Workspace routing (2026-10-31; remote scope corrected 2026-11-06)**: routing is a
  **task-level** judgment, not a device-level one. `$WORK_AREA_DEFAULT` (the device default)
  only backstops newly created artifacts; the actual area is resolved on the workspace side by
  `$WORKSPACE/scripts/area.py` + the registry `$WORKSPACE/areas.toml` (priority: explicit
  `--area` > path prefix > git remote > default). **The git remote applies only to paths
  outside the workspace**: a path inside the repo is either hit by a path prefix or "belongs to
  no area", in which case this repo's own origin (`github.com/<me>/workspace`) says who owns the
  repo, not who this task belongs to — letting it participate in matching earlier caused the
  workspace root, `work/_template` and `scripts/` to be classed `personal` on a machine that
  declared `work/acme`. That implementation **belongs to the workspace repo**; the routing
  contract is carried by the user-level /log skill, and the workspace repo's AGENTS.md documents
  the resolver (identity no longer duplicates it).
- **Device-value sources (2026-11-04)**: `{{env:...}}` resolution was changed to
  **process-environment first** (`WORKSPACE` / `WORK_AREA_DEFAULT`, with the old live claude
  settings' `WORK_AREA` kept compatible; the committed variant templates use
  `WORK_AREA_DEFAULT`), then `vars.yaml` + `state/vars.local.yaml`; an empty value does not
  override. Three visibility mechanisms: `build` prints the actual values and their sources
  (`env:WORK_AREA` / `vars.yaml(+local)`); the `fingerprint` hashes the **resolved values**
  along with everything else, so a tree built under another device's values is judged stale and
  refused by `deploy`; `doctor` gained a guard — the resolved `WORK_AREA_DEFAULT` must exist in
  `<WORKSPACE>/areas.toml` (parsed with `tomllib`, not a home-grown TOML subset); unregistered
  fails directly, and a missing registry is skipped and marked "unchecked" (the workspace is a
  soft dependency). Reason: previously the local file was the only source, and one machine had
  another machine's `personal` baked in (8 places across AGENTS.md and 4 memory/skill files) —
  rendering was all green and the semantics all wrong.
  - **Rejected alternatives** (each with an evidence reason): change only the local file's value
    and leave the engine alone — fixes the instance, not the class, and the same drift had
    already happened once; read the live `~/.claude/settings.json` at build time — claude-only,
    and an opencode-only device has no such file (opencode also has no config-level env); make
    `area.py` read the device file — does not touch the "value already baked into artifacts"
    layer and adds a cross-repo file dependency; make `build` hard-fail instead of `doctor` —
    `build_tree` is pure engine, tests use a fake workspace, and a new device may not have the
    workspace clone yet, which would turn a soft dependency into a hard one. So the guard lives
    in `doctor`, which `build-harness` / `review-harness` both run first.
  - **Known boundary (stated, not pretended away)**: `personal` is itself a legal area, so
    "copied another machine's legal value" is exactly the layer the **doctor guard cannot
    catch** — it only catches typos / unregistered values (the deploy step compares against this
    machine's `paths.work_area_default`, covering that layer; a device that never declared
    locally still relies on a human); when `areas.toml` is missing, `WORKSPACE` is not validated
    either (skipped the same way); `build/` is therefore sensitive to the shell environment, and
    the tests clear these three variables uniformly via `tests/conftest.py`.
  - **Convergence endpoint**: unify live settings' `env` and the workspace's `area.py` on
    `WORK_AREA_DEFAULT`, then delete the `WORK_AREA` alias — today the alias serves only the
    build side, and `area.py` only knows the new name.
  - **Environment writing (2026-11-06, a deploy step)**: the device's default area must land in
    the **user environment**. `area.py` reads only the process environment (`os.environ` — not
    the User/Machine registry, not any file), so writing only `state/vars.local.yaml` satisfies
    build while the runtime never sees it — in testing the name was empty in both User/Machine
    and pwsh/git-bash, so the `WORK_AREA_DEFAULT` fallback branch in `resolve()` was never
    reached. `deploy` therefore gained a step (skipped by `--no-env`): candidates come from
    `<WORKSPACE>/areas.toml` (soft dependency; missing/unreadable → `unchecked`, no failure),
    and the suggested value comes from `paths.work_area_default`. **No prompt only when it is
    already set and matches this machine's declaration** (the registry is one copy per device;
    membership ≠ this machine's intent — "copied another machine's legal value" is exactly the
    class it cannot catch, so the comparison is against the local declaration); when unset,
    unregistered, or different from the local declaration: on a TTY, prompt in-band (Enter keeps
    the current value; when the current value is not a registered area, that means the
    suggested value; `0` skips), and on a non-TTY without `--area`, print the difference and the
    command to run without writing; an unknown area is a hard error (exit 2, preventing a typo
    from silently landing artifacts in the wrong area). Write failure (including permission
    denied) and read-back mismatch both exit 2; the success message must state **it takes effect
    for new sessions only**. The position is deliberately **before the build-freshness gate**: a
    new device may not have a usable build yet, and that should not block the one step that
    makes routing work. Rejected: making `area.py` read `state/vars.local.yaml` (introduces a
    cross-repo file dependency, and the "artifacts already baked the old value" layer stays
    unsolved); making `doctor` do the writing (pre-flight is read-only by its present nature;
    guards and fixes do not mix).
  - **Implementation constraint**: this guard reads the registry with `tomllib`, so **the
    engine requires Python ≥ 3.11** (previously only `canonical/scripts/pyproject.toml`
    declared ≥3.10); when the registry cannot be read it fails as "cannot verify" with the
    specific reason, not disguised as "area not registered".
- **Memory pointers (2026-10-31)**: canonical text referencing a memory module uniformly writes
  `$CONFIG_REPO/canonical/principles/memory/<name>.md`. Both deployed-state spellings are
  forbidden, and both dangle: bare `memory/<name>.md` (the claude-side authoritative copy is
  `~/.claude/memory/`; the opencode side flattens and has no such directory) and
  `~/.claude/memory/<name>.md` (hardcodes the claude path; opencode has no such directory).
  Text that flows out with artifacts (like a comment in `templates/plan-template.md`) switches
  to prose and writes no path. `cfg doctor` and the tests guard this in both directions (a hit
  fails), scanning the support extensions `.sh/.py/.mjs/.toml/.txt`.
- **Migration status**: P-A (the `build/AGENTS.md` projection), P-B (commands become artifacts +
  the adapter switched to `build/opencode/commands/`), P-C (Z2/Z3 de-syntaxing, 35 occurrences
  cleared to zero + a hard gate in `tests/`) all completed 2026-10-30. S1's syntax axis closed
  there; remaining: P-D (the invocability axis) and P-E. The claude adapter's (P3) command
  `dest` must be `commands/user/`, sharing one source with the `/user:{id}` projection, or the
  syntax diverges.

### 10.4 Conclusion (answering "do we need one big variable file")

- **API keys**: extracted, but into gitignored `state/secrets.env`, not a shared file; vars.yaml
  records only reference names.
- **Models / gateways**: extracted into `vars.yaml gateways` — non-secret, reused across
  devices (the 2026-09 state: maintained redundantly across three agents); centralized, so one
  edit takes effect everywhere (currently only claude consumes it, see the §10.1 note; the
  benefit widens when workbuddy returns or opencode enables a self-supplied gateway).
- **Paths**: conventioned values like the workspace go into `vars.yaml paths`; the point is
  **convention alignment + clearing stale values** (the identity.md lesson), not templating.
- **No single mixed file**: keys and non-keys together either leak or force a redaction
  process; split into two files, the rule is one sentence.

## 11. Decision log (inherited + new)

- When adapting a machine, write back token-stripped; secrets are never committed.
- The migration methodology comes from MIGRATION-LOG-2026-08-mac.md /
  MIGRATION-LOG-2026-09-windows.md (the history was imported with the repository).
- MCP for the enterprise IM is explicitly excluded (user decision, 2026-09).
- Unified memory = route A (files first); B (MCP) kept as an extension (user Q&A, 2026-09).
- `~/.workbuddy/memory` whole-directory link straight through (Win=junction, mac=symlink),
  `mode: link` resolved per platform (user Q&A, 2026-09).
- The workspace stays a peer data repository, not included, only declared as a soft dependency
  (manifest dependencies + a bootstrap check reminder; no links or copies) (user Q&A, 2026-09).
- Scope boundary: profile level only (by physical location: `~/.claude`, `~/.workbuddy`,
  `~/.config/opencode`, and this repo's canonical/ are in; anything inside a project directory
  is out); project memory is included because it lives under the profile directory (user
  decision, 2026-09).
- Variable management = `vars.yaml` (committed) + `state/secrets.env` / `state/vars.local.yaml`
  (gitignored) + the three consumption rules; keys and non-keys in separate files (§10, user
  Q&A, 2026-09).
- **2026-10-27**: workbuddy moved out of the compatibility targets (opaque mechanism; iterate
  when needed; §3 findings kept); opencode models go through the official go subscription (no
  provider variables, see the §10.1 note); first release opencode-only (the P2/P3 re-ordering is
  in the §7 note), the Claude side deployed by claude-config during the transition (frozen to
  maintenance); the repository reset to the design baseline (the vibe-scaffold agent-init
  scaffold).
- **2026-10-30**: command references go through **render-time projection** (the canonical
  dialect `/user:<id>` + the adapter's `commands.syntax`) — no neutral tokens, no wording
  decoupling; three zones divided by consumption (rendered allowed / read-direct forbidden /
  verbatim forbidden), commands switched from links to rendered artifacts (DESIGN §10.3
  "command references"). Invocability becomes its own frontmatter axis (`model-invocable`) with
  a lint, rather than expecting the syntax fix to cover S9. Plan and migration path in
  `records/DECISION-2026-10-30-command-refs.md`.
- **2026-12-06**: on the claude side, reading a known URL switches to `WebFetch` first
  (settings set `skipWebFetchPreflight: true`, no longer denied), and the `web-reader` MCP is
  used only when `WebFetch` errors; MCP tool names are written per the server keys in
  `~/.claude.json` as `mcp__web-reader__webReader`, and researcher carries both tools. Live
  testing, credit comparison and reproduction steps in
  `records/DECISION-2026-12-06-webfetch-domain-check.md`.
- **2026-12-07**: the claude-side search tool chain gains the `deepseek-search` MCP.
  `canonical/scripts/deepseek_search_mcp.py` wraps DeepSeek's Search and Fetch APIs as MCP
  tools, deployed via the claude adapter's `scripts` whitelist; MCP registration
  (`~/.claude.json`) and the key (`DEEPSEEK_API_KEY` in `state/secrets.env`) are per-device and
  not deployed. Queries that must restrict source or date come before the native `WebSearch`
  (tested: it does not honor `allowed_domains`); researcher carries the `search` tool. Testing,
  billing and reproduction steps in `records/DECISION-2026-12-07-deepseek-search-mcp.md`.
