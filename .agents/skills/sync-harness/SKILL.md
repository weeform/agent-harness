---
name: sync-harness
description: Explain why live and build disagree and choose a path (stale build / hand-edited live / legacy orphans), manually carrying live changes back into canonical when needed. Triggers "sync", "live and repo disagree", "drift".
---

# Sync — diagnosing live → canonical and carrying changes back

**The goal is not "automatic reverse", but classifying the difference first, then deciding who
should change.** Reverse conversion is lossy (see below), so this is diagnosis + explicit
backfill only.

## When to use

- `harness diff` reports `differs` / `missing` / `orphan`
- Switching devices, inheriting a legacy directory
- Someone hand-edited things in live

## Step 1: classify

```powershell
cd <repo>
python bin\harness\cli.py doctor
python bin\harness\cli.py diff --agent <agent> --all
python bin\harness\cli.py status --agent <agent>
```

| Symptom | Class | Handling |
|---|---|---|
| `doctor` reports build stale, or `diff` shows differs at scale unrelated to a recent commit | **A. Stale build** | run `build-harness`, then re-diff |
| `differs` on a few files only, and the build content is the expected one | **B. Hand-edited live** | carry the changes back into canonical (step 2 below) |
| `orphan` (in live, not in build) | **C. Orphan** | retired content → `--park-orphans`; device-level content → declare it in the adapter's `ignore_orphans` |
| `missing` and the live directory is empty | **D. New device** | follow `deploy-harness`'s first migration |
| `status` / `deploy` report `the build tree holds a link`, or `diff` has a `build is a junction` line | **E. A link inside the build tree** | go through `build-harness`: move the link away, then build |
| `diff` has a `live is a junction … the build has files below it` line, or `status` reports `! link … on a destination's path` on stderr | **F. A link in live blocks a destination path** | use `deploy-harness`'s `--park-links`: the link itself is parked, then deployment proceeds normally; the content is not carried back into canonical |
| `build` / `status` / `deploy` report `cannot be read`, `diff` has an `a directory that cannot be read` line, or `doctor` reports `build/ holds a directory that cannot be read` | **G. An unreadable directory inside the build tree** | fix the directory first (permissions, unmounted drive), then `build-harness`; the engine will not route around it for you |

## Step 2: carry live changes back into canonical (class B)

No automatic reverse, because the build performs three kinds of **irreversible** transforms:

1. frontmatter key mapping (opencode **drops** keys like `allowed-tools`);
2. command-reference projection (`/user:x` → `/user-x`; the original spelling cannot be
   recovered);
3. composite artifacts (`AGENTS.md` = entry + 11 memory modules inlined; it cannot be split
   back).

So:

```powershell
# See exactly what changed in live (per file)
git --no-pager diff --no-index -- "<live file>" "build/<agent>/<rel>"

# Carry the intent back into canonical by hand (use the canonical dialect: /user:x, {{ref:<path>}})
# Then rebuild and deploy, so live returns to the build's snapshot
python bin\harness\cli.py build
python bin\harness\cli.py deploy --agent <agent> --apply --record
```

## Hard rules

1. **Decide who is right first**: if the change belongs in the repository → carry it back into
   canonical; if it should be discarded → just build + deploy over it (the old content goes to
   park).
2. **Never automate the reverse**: any "reconstruct canonical from build" automation will guess
   wrong on the three transforms above.
3. **Orphans have exactly two fates**: park (retired) or `ignore_orphans` (device-level, never
   the repository's).
4. **After carrying back into canonical, rebuild + deploy**, or live and build stay
   inconsistent.
