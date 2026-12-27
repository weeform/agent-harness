---
name: deploy-harness
description: Copy build/{agent} to this device's live directories (build → live), with park-based rollback; stale trees and trees holding links are always refused. Build and review must pass before deploying. Triggers "deploy", "publish to live", "sync to agent directories".
---

# Deploy — build/{agent} → live (**pure copy**)

**The only action in the whole model that writes to live.** Pure copy: live is a byte snapshot
of build; the engine creates no links and never writes through one.

## When to use

- `build` has run and the fingerprint is fresh
- `review-harness` has passed
- You want to switch a device to the current repository state

## Commands (fixed order)

```powershell
cd <repo>
python bin\harness\cli.py diff --agent opencode        # 1. see where build ↔ live differ
python bin\harness\cli.py deploy --agent opencode --dry-run   # 2. preview the plan
python bin\harness\cli.py deploy --agent opencode --apply --record   # 3. execute
python bin\harness\cli.py diff --agent opencode        # 4. target: all same
```

`--record` writes the result into the ledger (`state/deploy-manifest.json`); **changes without
`--record` are refused** (otherwise the next run would re-report what was just deployed).

## Device default area (deploy runs this automatically)

`deploy` checks `WORK_AREA_DEFAULT` from the user environment **before** the build-freshness
gate — it is the preferred source for `{{env:...}}` and the only input workspace `area.py`
recognizes (`state/vars.local.yaml` affects build only; the runtime never sees it).

```
  device area:
    = WORK_AREA_DEFAULT=work/acme (Windows user environment)   # correct: no prompt, no write
    ~ WORK_AREA_DEFAULT: unset -> work/acme (dry-run)
    ! WORK_AREA_DEFAULT is unset — pass --area <id> (personal, work/acme)
```

| Situation | Behavior |
|---|---|
| Set and matches this machine's `paths.work_area_default` | prints `=` only, no prompt (the registry is one copy per device; membership ≠ this machine's intent) |
| Unset / unregistered / differs from this machine's declaration + TTY | prompts in-band: candidates come from `$WORKSPACE/areas.toml`; Enter keeps the current value (when the current value is not a registered area, that means `paths.work_area_default`), `0` skips |
| Same + non-TTY (agent-driven deploy) | prints the difference and the command to run, writes nothing; `--area <id>` counts as explicit authorization |
| `--area` not in the registry | exit 2 (a typo would silently drop new artifacts into the wrong area) |
| Write refused / read-back fails | exit 2 |
| No workspace clone / `areas.toml` unreadable | `unchecked`, deploy proceeds (soft dependency) |
| `--no-env` | the whole step is skipped (shared machines / kiosks where changing the user environment is inappropriate) |

Writes Windows `HKCU\Environment` (on POSIX, an `export` line in `~/.profile`, login shells
only), then reads it back to verify. **Takes effect for new sessions only** — the current
session and running agents keep the old environment; do not claim routing has taken effect
within the same session.

## New device / first migration (one-time switches)

| Switch | When to use |
|---|---|
| `--park-links` | live still holds a symlink/junction in a copy path (copying would write through to the target). Without it, dry-run and apply are refused alike; with it, dry-run lists the link as `park-link`, and destinations behind the link are shown per the recomputed post-park result as `deploy` |
| `--park-unmanaged` | live holds legacy physical files (not deployed by us) → park them, then take over |
| `--park-orphans` | live holds files the build no longer produces → park them (except those inside `ignore_orphans`). A symlink/junction among the orphans is removed as the link itself; what it points to is untouched |

## Hard rules

1. **`--agent` is required**: bare `deploy` exits 2 — which agent to deploy on this machine
   must be an explicit decision.
2. **Refusals** (all exit 2): no `--agent`; `--dry-run` together with `--apply`; the build tree
   holds a symlink/junction or an unreadable directory (`--force` never crosses this); the
   build fingerprint is stale (only `--force` crosses this); changes (including parks) without
   `--record`; a link in a copy path without `--park-links`.
3. **park never deletes**: replaced content goes to `state/parked/<timestamp>/`; rollback is
   moving it back.
4. **Never hand-edit live**: edits are overwritten by the next deploy; to keep something, use
   `sync-harness`.
5. **Unmanaged paths are never touched**: `~/.claude/projects|sessions|settings.json`,
   `~/.config/opencode/opencode.jsonc|service.json|plugins/wide-preview` are outside the
   `entries` whitelist.

## Acceptance

```
harness diff --agent X   →  {'same': N}          (no differs / missing / orphan)
harness status --agent X →  {'noop': N}
```

If `status` reports `! link … on a destination's path` on stderr and exits 1, a link still sits
in a destination path in live: deploy again with `--park-links`.
