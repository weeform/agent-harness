"""Diff (L2, read-only) — build/<agent> vs the live tree, including what live has but build doesn't.

Answers three questions without touching anything:
- **missing**  : build has it, live doesn't
- **differs**  : both have it, bytes (or link shape) differ
- **orphan**   : live has it inside an owned directory, build doesn't

Orphans matter because a copy deployment never deletes: a renamed or removed file would otherwise
linger in live forever. Reporting them is how `--park-orphans` gets its input.

A **dangling link** is an orphan too. It occupies the path — and on Windows a link whose target
vanished still lists as an entry — so `Path.is_file()` (which follows the link) must not be the
test; that hid 16 stale command links on a migrated device (2026-11-03).

A **link is one entry, at its own path**. Neither tree is listed through one: a directory
junction or a symlink inside an owned directory is listed as that path, and the files behind it
are not orphans. They belong to wherever the link leads — on a device once deployed by junction,
to this repository's own sources — and listing them is how `--park-orphans` came to move files
out of a directory no adapter owns. A link in live is not an orphan when the build has files
below it: those are compared by reading through it, and the link itself is `--park-links`' to
park. That read-only comparison is what tells a device deployed by junction that its links
already hold the right content. A link in the build tree is compared with nothing — `build`,
`deploy` and `status` refuse such a tree — and what live holds below it is not judged either. A
directory in the build tree that cannot be read is reported the same way.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from harness.inspector import is_link, list_tree

__all__ = ["DiffRow", "report"]


@dataclass(frozen=True)
class DiffRow:
    rel: str
    state: str  # "same" | "missing" | "differs" | "orphan"
    detail: str = ""


def _present(path: Path) -> bool:
    """True when the path occupies a slot, even if it is a link whose target is gone."""
    return path.exists() or is_link(path)


def _shape(path: Path) -> str:
    return "symlink" if path.is_symlink() else "junction"


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def report(build_root: Path, live_root: Path, entries: Sequence[str]) -> list:
    """Compare one agent's build tree with its live tree, limited to owned `entries`."""
    build_root, live_root = Path(build_root), Path(live_root)
    owned = set(str(e) for e in entries)

    build_files = {}
    build_links = {}  # rel -> the link
    closed = []  # directories that could not be read, by rel
    for top in sorted(owned):
        path = build_root / top
        if is_link(path):
            build_links[top] = path
        elif path.is_file():
            build_files[top] = path
        elif path.is_dir():
            errors = []
            files, links = list_tree(path, errors=errors)
            for f in files:
                build_files[f.relative_to(build_root).as_posix()] = f
            for link in links:
                build_links[link.relative_to(build_root).as_posix()] = link
            closed += [Path(error.filename).relative_to(build_root).as_posix() for error in errors]

    rows = []
    for rel in sorted(build_files):
        src = build_files[rel]
        dest = live_root / rel
        # a dangling link still occupies the path — report it as a link, not as absent
        if not _present(dest):
            rows.append(DiffRow(rel, "missing"))
        elif is_link(dest):
            rows.append(DiffRow(rel, "differs", f"live is a {_shape(dest)}"))
        elif dest.is_dir():
            rows.append(DiffRow(rel, "differs", "live is a directory"))
        elif _hash(src) != _hash(dest):
            rows.append(DiffRow(rel, "differs", "content"))
        else:
            rows.append(DiffRow(rel, "same"))
    for rel, link in sorted(build_links.items()):
        rows.append(DiffRow(rel, "differs",
                            f"build is a {_shape(link)}: what it points at is not compared"))
    for rel in sorted(closed):
        rows.append(DiffRow(rel, "differs", "build: a directory that cannot be read — "
                                             "what it holds is not compared"))

    live_files = {}  # rel -> (path, is a link)
    for top in sorted(owned):
        path = live_root / top
        if is_link(path) or (_present(path) and not path.is_dir()):
            live_files[top] = (path, is_link(path))
        elif path.is_dir():
            files, links = list_tree(path)
            for f in files + links:
                live_files[f.relative_to(live_root).as_posix()] = (f, is_link(f))
    for rel in sorted(set(live_files) - set(build_files)):
        if _unjudged(rel, list(build_links) + closed):
            continue  # below a link or an unreadable directory in the build tree
        path, linked = live_files[rel]
        if linked and any(item.startswith(rel + "/") for item in build_files):
            rows.append(DiffRow(rel, "differs",
                                f"live is a {_shape(path)} and the build has files below it, "
                                "compared through it"))
            continue
        detail = "live has it, build does not"
        if linked:
            detail += f"; a {_shape(path)}, and what it points at is not listed"
        rows.append(DiffRow(rel, "orphan", detail))

    return rows


def _unjudged(rel: str, above: Iterable) -> bool:
    """True for a path that is, or lies below, one of `above`: a link or an unreadable directory
    in the build tree, of which this comparison knows nothing."""
    return any(rel == item or rel.startswith(item + "/") for item in above)


def summarise(rows: Iterable) -> dict:
    out: dict = {}
    for row in rows:
        out[row.state] = out.get(row.state, 0) + 1
    return out
