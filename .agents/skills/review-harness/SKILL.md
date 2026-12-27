---
name: review-harness
description: This repository's quality gate — review changes to canonical content and the harness engine, run the content guards and tests, and preview the blast radius with the build diff. Use before committing. Triggers "review", "review harness", "pre-commit check".
---

# Review — the quality gate for this repository's changes

What gets reviewed is **this repository's own artifacts**: `canonical/` content, `adapters/`,
the `bin/harness/` engine, `docs/`.

## When to use

- Before committing (especially after touching canonical / the engine / an adapter)
- To see "what this change would make live look like"

## Check order (all mechanically reproducible)

```powershell
cd <repo>
python bin\harness\cli.py doctor                 # 1. 12 pre-checks: content guards + environment + fingerprint freshness
python -m pytest tests -q                        # 2. contract tests
python bin\harness\cli.py build --dry-run        # 3. which artifacts would change
git --no-pager diff --stat                       # 4. source change surface
```

To see artifact differences (build/ is gitignored, git cannot see it):

```powershell
python bin\harness\cli.py build        # land in build/ first
python bin\harness\cli.py diff         # compare with live; or read the files under build/<agent>/ directly
```

## Content-zone rules (the manual part)

Whether a command's identity or always-on text orders a user-only command is already decided by
`lint.py` inside `build` and `doctor`; whether `{{ref:…}}` targets exist is checked by `build`
at render time. Fix content first when those go red. What is reviewed by hand is what the
machine cannot judge.

| Zone | Rule |
|---|---|
| **Rendered** (commands / agents / entry) | frontmatter maps per the adapter's policy (`allow` / `transform` / `add`); command references are written `/user:<id>` and projected into each agent's spelling at build; agent-specific passages use `<!-- agent:name -->…<!-- /agent -->` (exact match at line start only, no nesting) |
| **Verbatim** (memory / skills / support / scripts) | layout and frontmatter preserved as-is, while slots, agent blocks and command references in markdown bodies are still projected — not a byte-for-byte copy. Skills and support assets carry no command syntax by rule: `/user:` inside non-markdown assets is not projected, which is exactly what doctor's "non-rendered zones carry no command syntax" looks for |
| **Asset references** | always written `{{ref:<canonical-path>}}` (e.g. `{{ref:principles/memory/x.md}}`); the build projects them to the agent's live path, and inline content to section names. Memory pointers never carry deployed paths |
| **Command identity** | a command lives only at `canonical/commands/user/<id>.md`; ids are lowercase letters, digits and hyphens; references are judged as written (`/User:commit`, `/user:my_cmd` are not references). Who may start a command differs per agent: on OpenCode only the user, and Codex CLI is not the model — the entry's per-agent blocks for those two separate "ordered" from "merely named" commands |
| **adapter** | differences live only in `adapter.yaml`: commands (`path_style` / `ref_sep` / `syntax` / `frontmatter`, plus DSH's `projection` / `ref_style`), `entry.renderer`, `agents_format` and `agents` overlays, `home_dir`, `targets`, `notes`. The engine has no branch on agent names, and content is never changed for a single agent |

## Output format

```
**Status:** Approved | Approved with changes | Rejected — <one-line reason>
**Findings:** (by severity)
- [High] file:line — problem → impact → suggestion
- [Med] …
- [Low] …
**Verification:** doctor ✓ / pytest N passed / build changed M files
```

## Hard rules

1. **Never weaken a guard to pass the gate**: each of doctor's content guards maps to a class
   of "renders fine but outputs wrong" failure (`ARCHITECTURE.md` §4, §5). Fix the content, not
   the check.
2. **build/ and live are not review objects**: they are artifacts; review looks only at
   `canonical/`, `adapters/`, `bin/`, `docs/`.
3. **Actually run it**: `pytest` and `doctor` must actually execute — "looks fine" is not
   accepted.
