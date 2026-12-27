---
name: build-harness
description: Generate build/{agent} artifacts from canonical (rendering + verbatim projection + build fingerprint). Use after editing canonical/adapters, before deploying. Triggers "build", "rebuild", "generate artifacts", "after editing canonical".
---

# Build — canonical/adapters → build/{agent}/

**The only artifact-generation entry point.** `build/` is generated (gitignored) and is never
hand-edited.

## When to use

- You edited `canonical/` (commands / agents / skills / memory / entry)
- You edited `adapters/*/adapter.yaml`, `vars.yaml`, or `state/vars.local.yaml`
- Before deploying (`deploy` uses the fingerprint to reject a stale tree)

## Commands

```powershell
cd <repo>
python bin\harness\cli.py doctor                  # content guards + environment checks; fix reds first
python bin\harness\cli.py build --dry-run         # preview: which files would change
python bin\harness\cli.py build                   # write for real + write the build fingerprint
```

Artifact layout (one rel path, two roots):

```
build/claude/{CLAUDE.md, agents/, commands/user/, memory/, skills/, scripts/}
build/opencode/{AGENTS.md, agents/, commands/user-*, skills/, plugins/}
        ↓ copy
~/.claude/<rel> · ~/.config/opencode/<rel>
```

## Hard rules

1. **Edit sources, not artifacts**: `canonical/` (plus `adapters/`, `vars.yaml`). Both `build/`
   and live are artifacts.
2. **build prunes**: files under `build/<agent>/` that the build no longer produces are deleted
   (they are generated, not data). If the tree contains a symlink/junction, build refuses
   outright — writes and cleanup would pass through the link and land elsewhere; move the link
   away, then build.
3. **Fingerprint**: a successful build writes `build/.fingerprint.json`; editing sources without
   rebuilding → `deploy` refuses outright.
4. **Two production kinds**:
   - Rendered: commands / agents / entry (`CLAUDE.md`, `AGENTS.md`)
   - Verbatim: memory / skills / support / scripts — layout and frontmatter preserved as-is,
     while slots, agent blocks and command references in markdown bodies are projected as usual;
     skills and support assets carry no command syntax by rule, and `doctor` reports violations
5. **Namespacing**: `canonical/commands/user/x.md` → claude `commands/user/x.md` (`/user:x`),
   opencode `commands/user-x.md` (`/user-x`). Driven by the adapter's `path_style` / `ref_sep`.

## Failure handling

| Symptom | Handling |
|---|---|
| `doctor` reports a memory pointer / built-in command conflict | fix the `canonical/` content, not the guard |
| `doctor` reports `non-rendered zones carry no command syntax` | a skill or support asset contains `/user:` → remove it, or move the content into a rendered zone |
| `unresolved ${vars.x}` (in an overlay) | add the variable to `vars.yaml` / `state/vars.local.yaml` |
| after build, `deploy` still says stale | what changed was `build/` or live — revert it (artifacts must not be hand-edited) |
| `build refused: its tree holds a link` | a symlink/junction got into `build/`: move it away, then build (the engine will not touch it for you) |
| `build refused: its tree cannot be read` | `build/` holds an unreadable directory (permissions, unmounted drive): fix it, then build — nobody can see links inside it |
