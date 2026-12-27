"""Observation layer (L2) — read live state and turn it into `Observed`.

Rules this module keeps:
- **Facts only.** No judgement, no normalisation (the planner normalises), no action.
- **Read-only.** It never writes, parks, or deletes; `LocalFS` exposes no write calls at all.
- **Junction-aware.** `Path.is_symlink()` is False for Windows directory junctions, so a
  junction-only check would report every directory link as a plain directory (real bug, 2026-11-02).
- **A link is a leaf.** Nothing here walks into one: the one walk of a tree (`walk_tree`, which
  `list_tree` is built on) reports a link at its own path and never what it points at.
"""

from __future__ import annotations

import hashlib
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Protocol, Sequence

from harness.planner import Observed, Target

__all__ = ["LiveFS", "LocalFS", "StatusInspector", "is_junction", "is_link", "list_tree", "walk_tree"]


class LiveFS(Protocol):
    """Read-only view of the host filesystem (the only thing the inspector is allowed to use)."""

    def exists(self, path: str) -> bool: ...
    def link_kind(self, path: str) -> str: ...  # "none" | "symlink" | "junction"
    def link_target(self, path: str) -> Optional[str]: ...
    def file_hash(self, path: str) -> Optional[str]: ...
    def entries(self, path: str) -> Optional[tuple]: ...


@dataclass(frozen=True)
class LocalFS:
    """Real host filesystem. Read-only by construction (no write methods exist)."""

    def exists(self, path: str) -> bool:
        return Path(path).exists() or is_link(Path(path))

    def link_kind(self, path: str) -> str:
        p = Path(path)
        if p.is_symlink():
            return "symlink"
        if is_junction(p):
            return "junction"
        return "none"

    def link_target(self, path: str) -> Optional[str]:
        if self.link_kind(path) == "none":
            return None
        try:
            return os.readlink(path)
        except OSError:
            return None

    def file_hash(self, path: str) -> Optional[str]:
        p = Path(path)
        if not p.is_file():
            return None
        digest = hashlib.sha256()
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def entries(self, path: str) -> Optional[tuple]:
        p = Path(path)
        if not p.is_dir():
            return None
        try:
            return tuple(sorted(child.name for child in p.iterdir()))
        except OSError:
            return None


def is_junction(p: Path) -> bool:
    """A directory junction. `Path.is_symlink` is False for one, and `Path.is_junction` exists
    only from Python 3.12: below it, a check that leaned on the missing method read a junction
    as a plain directory. The reparse tag that method tests is readable on every version the
    engine runs on, so this is the one definition; the executor, the diff and the CLI use it too."""
    if sys.platform != "win32":
        return False
    try:
        return os.lstat(p).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    except OSError:
        return False


def is_link(p: Path) -> bool:
    """A symlink or a junction: a path that leads somewhere else."""
    return p.is_symlink() or is_junction(p)


def walk_tree(root: Path, strict: bool = False, errors: list = None):
    """Like `os.walk`, and it never enters a link. Yields `(here, directories, files, links)` for
    each directory, top down: the lists hold paths, a link — a symlink or a junction, to a file or
    to a directory, live or dangling — sits in `links` at its own path, and what it points at is
    never walked. A root that does not exist, or is itself a link, yields nothing. A directory that
    cannot be read raises with `strict`; with `errors`, a list, its `OSError` goes there — naming
    the directory in `filename` — and the walk goes on without it; with neither it is passed over."""

    def report(error: OSError):
        if strict:
            raise error
        if errors is not None and not isinstance(error, FileNotFoundError):
            errors.append(error)

    if is_link(root):
        return
    for base, dirs, names in os.walk(root, onerror=report):
        here = Path(base)
        kept, inside, found = [], [], []
        for name in dirs:
            path = here / name
            (found if is_link(path) else kept).append(path)
        dirs[:] = [p.name for p in kept]  # os.walk descends into what is left here only
        for name in names:
            path = here / name
            (found if is_link(path) else inside).append(path)
        yield here, kept, inside, found


def list_tree(root: Path, strict: bool = False, errors: list = None) -> tuple:
    """`(files, links)` at and under `root`, in sorted order, looking into no link.

    A link — a symlink or a junction, to a file or a directory, live or dangling — is reported at
    its own path, and what it points at is not listed. What a link leads to may be a directory
    nobody here owns, and walking into one is how a prune, a hash or a comparison comes to act on
    files that are not its own. `root` itself, when it is a link, is the only entry. A directory
    that cannot be read raises its `OSError` with `strict`: a caller about to write into the tree
    must not take a directory it could not see for an empty one. A caller that only reports gives
    `errors` instead, a list that receives each such error.
    """
    if is_link(root):
        return [], [root]
    files, links = [], []
    for _here, _dirs, inside, found in walk_tree(root, strict, errors):
        files += inside
        links += found
    return sorted(files), sorted(links)


@dataclass(frozen=True)
class StatusInspector:
    fs: LiveFS

    def inspect(
        self,
        target: Target,
        record: Optional[dict] = None,
        desired_hash: Optional[str] = None,
        expected_children: Sequence[str] = (),
        skipped: bool = False,
    ) -> Observed:
        """Snapshot one destination. `record` is the ledger entry (absence ⇒ never managed)."""
        dest = target.dest
        exists = self.fs.exists(dest)
        kind = self.fs.link_kind(dest) if exists else "none"
        is_link = kind != "none"

        foreign: tuple = ()
        if exists and not is_link and self.fs.entries(dest) is not None:
            expected = set(expected_children)
            # 排序在本层保证：契约要求"顺序稳定"，不能依赖文件系统的遍历顺序
            foreign = tuple(sorted(e for e in (self.fs.entries(dest) or ()) if e not in expected))

        return Observed(
            exists=exists,
            is_link=is_link,
            link_target=self.fs.link_target(dest) if is_link else None,
            desired_hash=desired_hash,
            recorded_hash=(record or {}).get("sha"),
            actual_hash=(None if is_link or not exists else self.fs.file_hash(dest)),
            managed=record is not None,
            foreign_entries=foreign,
            skipped=skipped,
        )
