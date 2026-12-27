#!/usr/bin/env python3
"""Classify a staged diff into a commit review lane.

Why this exists: the review gate used to judge significance by file count and by
"when in doubt", which correlates badly with risk — a five-file log commit looked
riskier than a one-file behaviour change. The lane is derived from the *kind* of
file being touched, which is readable from the diff and reproducible: the same
diff always yields the same lane, and the reasoning is printed per file.

A path is judged by where it stands and by what it is in git: a deletion by what
the file was, a type change by what it was and by what it is now, a symlink by
the directory it sits in (a retargeted ".claude/skills" changes what the agent
loads; a link no rule matches is `unknown`, which asks rather than skips), a
submodule pointer as a dependency change.

Usage: commit-lane.py [--repo <dir>] [--commit <sha>] [--json]
With --commit a merge is judged by what it brought to its first parent; anything that is
not a commit is refused.
Exit: 0 unless git itself fails.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

# --- classification table -------------------------------------------------
# Ordered: the first match wins. Extend these tuples when a new file type shows
# up in a real repo; do not add "smart" heuristics (whitespace-only and
# pure-substitution detection measured at ~1% of commits and are not worth it).

SECURITY_EXT = (".pem", ".key", ".p12", ".pfx")

HOUSEKEEPING_NAMES = (
    ".gitignore", ".gitkeep", ".editorconfig", ".dockerignore",
    "license", "license.md", "license.txt", "codeowners",
)

CODE_EXT = (
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".cs",
    ".sh", ".bash", ".ps1", ".rb", ".php", ".c", ".cpp", ".h", ".hpp", ".swift", ".kt",
    ".scala", ".lua", ".vue", ".svelte", ".ipynb",
)

CONFIG_EXT = (
    ".toml", ".cfg", ".ini", ".lock", ".gradle", ".json", ".yaml", ".yml", ".plist",
    ".conf", ".service", ".env", ".gitattributes",
)
CONFIG_NAMES = (
    "makefile", "dockerfile", "requirements.txt", "poetry.lock", "go.mod", "go.sum",
    "cargo.lock", "pom.xml", "pipfile",
)

SCHEMA_EXT = (".sql",)

DATA_EXT = (
    ".csv", ".parquet", ".xlsx", ".xls", ".db", ".sqlite", ".pkl", ".npy", ".npz",
    ".h5", ".feather", ".arrow", ".jsonl",
)

DOCS_EXT = (
    ".md", ".mdx", ".txt", ".rst", ".pdf", ".docx", ".pptx", ".png", ".jpg", ".jpeg",
    ".svg", ".gif", ".webp", ".drawio",
)

WEB_EXT = (".html", ".css")

# Prompt surface: markdown here changes agent behaviour even though it is "just text".
# INSTRUCTION_DIRS match as a directory anywhere in the tree — ".claude/rules/",
# ".github/prompts/" and "canonical/commands/" alike — but not under a documentation
# root, where "commands" is a folder of documentation.
INSTRUCTION_ROOTS = ("canonical/", "adapters/")
INSTRUCTION_DIRS = ("memory", "skills", "commands", "agents", "prompts", "templates", "rules")
INSTRUCTION_NAMES = ("agents.md", "claude.md", "claude.local.md", "copilot-instructions.md")
DOC_PREFIX = (
    "docs/", "records/", "research/", "plans/", "specs/", "logs/", "reports/",
    "notes/", "series/",
)

# classes that cannot change executable behaviour
INERT = {"docs", "data", "housekeeping"}
# how far a class reaches: an inert class, an unrecognised one, one that needs a review
RANK = {"docs": 0, "data": 0, "housekeeping": 0, "unknown": 1}


def classify(path: str, mode: str = "") -> str:
    """Return the file class for one changed path, as it is at `mode` (the old or the new one)."""
    low = path.lower().replace("\\", "/")
    name = low.rsplit("/", 1)[-1]

    if name.startswith(".env") or any(name.endswith(e) for e in SECURITY_EXT):
        return "security"
    if mode == "160000":                      # submodule pointer: a dependency change
        return "config"
    if (name.startswith("test_") or "_test." in name or ".test." in name
            or ".spec." in name or low.startswith(("tests/", "test/", "spec/"))):
        return "test"
    if any(low.endswith(e) for e in CODE_EXT):
        return "code"
    if any(low.endswith(e) for e in SCHEMA_EXT) or "/migrations/" in low:
        return "schema"
    if (name in INSTRUCTION_NAMES or low.startswith(INSTRUCTION_ROOTS)
            or name.startswith(("agents.", "claude.")) or "/skills/" in low
            or (not low.startswith(DOC_PREFIX)
                and any(f"/{d}/" in f"/{low}" for d in INSTRUCTION_DIRS))
            # a symlink can stand for a whole directory: ".claude/skills" decides what is loaded
            or (mode == "120000" and not low.startswith(DOC_PREFIX)
                and any(f"/{d}/" in f"/{low}/" for d in INSTRUCTION_DIRS))):
        return "instruction"
    if name in CONFIG_NAMES or any(low.endswith(e) for e in CONFIG_EXT):
        return "config"
    if name in HOUSEKEEPING_NAMES:
        return "housekeeping"
    if any(low.endswith(e) for e in DATA_EXT):
        return "data"
    if any(low.endswith(e) for e in WEB_EXT):
        return "docs" if low.startswith(DOC_PREFIX) else "code"
    if low.startswith(DOC_PREFIX) or any(low.endswith(e) for e in DOCS_EXT):
        return "docs"
    return "unknown"


def lane(classes) -> str:
    """skip when everything is inert, ask when only unrecognised types are left."""
    classes = set(classes)
    if not classes:
        return "none"
    if classes <= INERT:
        return "skip"
    if classes <= INERT | {"unknown"}:
        return "ask"
    return "review"


def _git(*args: str, cwd: str = "") -> str:
    """git's stdout, or a one-line stop — git's own first error line, never a traceback."""
    try:
        result = subprocess.run(
            ("git", "-c", "core.quotePath=false") + args,
            capture_output=True, encoding="utf-8", errors="replace", cwd=cwd or None,
        )
    except OSError as exc:
        raise SystemExit(f"cannot run git in {cwd or 'the current directory'}: {exc}")
    if result.returncode != 0:
        raise SystemExit((result.stderr or "git failed").strip().split("\n")[0])
    return result.stdout


def _entries(raw: str):
    """(path, mode, moved_away) for each way a changed path is seen in `git diff --raw` output.

    A path is classified at the mode git gives it. A deletion is judged by what the file was —
    its old mode — so a submodule removed under docs/ is still a dependency change. A type change
    is judged twice, by what the file was and by what it is now, so a Python file turned into a
    symlink stays code. A rename yields two entries, the new path and the old one: leaving a
    behaviour-bearing location is itself a behaviour change (a rule file moved into docs/ stops
    being loaded), and `lane()` then takes the higher class of the two. A copy yields only the
    new path — the original stays where it was.
    """
    out = []
    # not str.splitlines(): it also cuts inside a path, at U+2028 and similar characters,
    # which git leaves unquoted here
    for line in raw.split("\n"):
        if not line.startswith(":"):
            continue
        meta, _, paths = line.partition("\t")
        old_mode, new_mode, _, _, status = meta.lstrip(":").split()
        status = status[:1]                  # a rename carries its similarity score: "R100"
        # renames/copies put "old\tnew" after the status; the new path is the target
        fields = [p.strip() for p in paths.split("\t")]
        path = fields[-1]
        if status == "T":
            out.append((path, old_mode, False))
        out.append((path, old_mode if status in ("D", "U") else new_mode, False))
        if len(fields) > 1 and status == "R":
            out.append((fields[0], old_mode, True))
    return out


def entries_for(sha: str = "", repo: str = ""):
    # outside a repository `git diff --cached` turns into a comparison of two paths and fails
    # with a page of usage; this check fails with what is actually wrong
    _git("rev-parse", "--git-dir", cwd=repo)
    if sha:
        # a blob or a tree would print its content, not a diff
        kind = _git("cat-file", "-t", sha, cwd=repo).strip()
        if kind not in ("commit", "tag"):
            raise SystemExit(f"{sha} is a {kind}, not a commit")
        # a merge is judged by what it brought to its first parent: its default listing shows
        # only the paths that differ from every parent, so a merge that brings code reads as empty
        return _entries(_git("show", "--raw", "--no-abbrev", "--format=", "-m", "--first-parent",
                             sha, cwd=repo))
    return _entries(_git("diff", "--cached", "--raw", "--no-abbrev", cwd=repo))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Commit review lane for the staged diff.")
    parser.add_argument("--commit", metavar="SHA", help="classify an existing commit instead (first parent for a merge)")
    parser.add_argument("--repo", metavar="DIR", default="",
                        help="the repository whose staged diff is classified (default: this directory)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    # one line per path: a path seen twice (a type change) keeps the class that reaches furthest
    highest = {}
    for path, mode, moved_away in entries_for(args.commit, args.repo):
        cls = classify(path, mode)
        key = (path, moved_away)
        if key not in highest or RANK.get(cls, 2) > RANK.get(highest[key], 2):
            highest[key] = cls
    classified = sorted((cls, path, moved_away) for (path, moved_away), cls in highest.items())
    result = lane([c for c, _, _ in classified])

    if args.json:
        files = [{"class": c, "path": p, **({"moved_away": True} if old else {})}
                 for c, p, old in classified]
        print(json.dumps({"lane": result, "files": files}, indent=2))
        return 0

    print(f"lane: {result}")
    for cls, path, moved_away in sorted(classified):
        print(f"  {cls:<12}  {path}" + ("   (moved away)" if moved_away else ""))
    if result == "ask":
        unknown = [p for c, p, _ in classified if c == "unknown"]
        print(f"\nunrecognised: {', '.join(unknown)}")
        print("Ask the user which lane applies; do not guess.")
    return 0


if __name__ == "__main__":
    # a path the console cannot encode must not stop the lane from being printed
    sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
