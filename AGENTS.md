# agent-harness

> Single-source agent configuration repo: canonical agent-agnostic content, per-agent adapters, and a deploy CLI that renders/copies them into local agent directories (`~/.claude`, `~/.codex`, `~/.config/opencode`, `~/.dsh`). Current architecture: [ARCHITECTURE.md](ARCHITECTURE.md). Design history: [DESIGN.md](DESIGN.md), the historical design record of the first engine.

## State & History

Architecture: `ARCHITECTURE.md` is authoritative for what the system is. `DESIGN.md` is the historical design record (Evolution): read it for why a decision was made, not for what the system does — its §7 phase table belongs to the retired engine and is not a roadmap. Open items are recorded where they were found (`ARCHITECTURE.md` §10).

Device deploy/drift state: run `python bin/harness/cli.py status --agent <id>` (device-local
`state/deploy-manifest.json` — never committed).

This is the public edition of a private repo: decision, review, deployment and migration records
(`records/`) and retired content (`archive/`) are not published, so references to them do not resolve here.

## Two Concepts — Do Not Confuse

| Layer | Location | Purpose |
|-------|----------|---------|
| **Repo's own harness** | dot-prefixed dirs (`.claude/`, `.agents/`, `.github/`) + root entry files | Configures agent sessions operating ON this repo (deploy/sync/review skills live here; never deployed) |
| **Deployable source** | named dirs (`canonical/`, `adapters/`, `bin/`) + `manifest.yaml`; `build/` is generated from them | The "code": content deployed to TARGET machines' agent directories |

**Boundary rule:** the deploy engine never touches dot-prefixed directories; dot-prefixed content never deploys.

## Working Mode

| Mode | When | What to load |
|------|------|--------------|
| **Service** | Deploy / sync / status operations on this repo's artifacts | `ARCHITECTURE.md` §2 (pipeline and CLI) and §5 (deploy safety) |
| **Self-dev** | Changing repo structure, adapters, design, or skills | `ARCHITECTURE.md` in full; `DESIGN.md` for the history of a decision; `docs/module-knowledge.md` (once created) |

**Deploy consent:** never run `deploy` for this repo's harness on your own initiative — only when the user explicitly invokes the deploy-harness skill or explicitly asks to deploy. Committing harness changes is not deploy consent; live directories are updated only on an explicit deploy request.

## Agent Setup

| File | Purpose |
|------|---------|
| `.claude/CLAUDE.md` | Claude Code entry point (imports this file) |
| `.claude/skills` | Symlink to `.agents/skills/` for Claude skill discovery |
| `.claude/settings.json` | Shared permissions baseline (checked in; personal overrides go to `settings.local.json`, gitignored) |
| `.github/copilot-instructions.md` | GitHub Copilot entry point |
| `.agents/skills/` | Repo-harness skills — `build-harness` / `review-harness` / `deploy-harness` / `sync-harness`, entry points over `bin/harness/cli.py`. Never deployed to agents. |

## Adding Knowledge Later

Once the structure is rolled out, run from the [vibe-scaffold](https://github.com/weeform/vibe-scaffold) repo (private — a maintainer-only step):

```
/vibe-learn-repo <path-to-this-repo>   # generates docs/module-knowledge.md
```
