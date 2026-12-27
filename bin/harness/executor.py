"""Execution layer (L2) — the ONLY module that writes to live directories.

Rules:
- `ask` / `noop` / `commit` never touch the filesystem (E1/E2): a refusal is a refusal.
- Nothing is ever deleted: whatever was at the destination is **moved** into the park root (E5),
  under a path that mirrors the destination — two files sharing a basename never overwrite each
  other's backup.
- Idempotent: applying an action twice converges; a second pass plans `noop` (E6).
- Directory links are junctions on Windows (no privilege needed); file links are symlinks.
- A link is moved as a link: `os.replace` moves the junction or the symlink itself, and across
  volumes the junction is made again at the new place. What a link points at is never copied or
  removed through it.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, Protocol

from harness.inspector import is_junction, is_link
from harness.planner import Action, Target

__all__ = ["ApplyResult", "DeviceFS", "Executor", "ExecutorError", "LocalDeviceFS"]


class ExecutorError(Exception):
    """A deploy could not be carried out. Never swallowed — it aborts the batch."""


@dataclass(frozen=True)
class ApplyResult:
    action: Action
    status: str  # "applied" | "noop" | "refused"
    detail: str = ""
    parked_to: Optional[str] = None
    changed: tuple = ()


class DeviceFS(Protocol):
    def exists(self, path: str) -> bool: ...
    def is_dir(self, path: str) -> bool: ...
    def ensure_parent(self, path: str) -> None: ...
    def move(self, src: str, dst: str) -> None: ...
    def remove_link(self, path: str) -> None: ...
    def make_link(self, dest: str, src: str) -> str: ...
    def copy_file(self, dest: str, src: str) -> str: ...


def _as_given(text: str) -> str:
    """The path `os.readlink` names, spelled as `CreateJunction` takes it. A junction answers with
    the extended-length prefix (`\\\\?\\C:\\...`); handed back as it came, the new junction would
    carry the prefix twice and resolve to nothing. A network path is refused: `CreateJunction`
    stores its text after `\\??\\` as it is, and a junction made that way resolves to nothing —
    the old link is left in place rather than swapped for a dead one."""
    extended, network = "\\\\?\\", "\\\\?\\UNC\\"
    if text.startswith(network) or (text.startswith("\\\\") and not text.startswith(extended)):
        raise ExecutorError("a junction to a network path cannot be made again on another volume — "
                            "it is left where it is; move the park directory onto its volume, or "
                            "park the link by hand")
    return text[len(extended):] if text.startswith(extended) else text


@dataclass(frozen=True)
class LocalDeviceFS:
    """Host filesystem writes. Kept deliberately small — the planner/inspector never see it."""

    def exists(self, path: str) -> bool:
        return Path(path).exists() or is_link(Path(path))

    def is_dir(self, path: str) -> bool:
        return Path(path).is_dir()

    def ensure_parent(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    def move(self, src: str, dst: str) -> None:
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(src, dst)  # same volume: atomic, keeps the inode
        except OSError:
            if is_junction(Path(src)):
                # `shutil.move` would copy what the junction points at; the link is what is parked
                import _winapi  # noqa: PLC0415 - Windows-only, imported lazily

                _winapi.CreateJunction(_as_given(os.readlink(src)), dst)
                os.rmdir(src)
                return
            shutil.move(src, dst)  # cross volume; a symlink is made again, not followed

    def remove_link(self, path: str) -> None:
        p = Path(path)
        if is_junction(p):
            os.rmdir(path)  # removes the junction only, never the target's content
            return
        p.unlink()

    def make_link(self, dest: str, src: str) -> str:
        if self.is_dir(src):
            if sys.platform == "win32":
                import _winapi  # noqa: PLC0415 - Windows-only, imported lazily

                _winapi.CreateJunction(str(Path(src).resolve()), str(Path(dest).resolve()))
                return "junction"
            os.symlink(src, dest, target_is_directory=True)
            return "symlink"
        os.symlink(src, dest)
        return "symlink"

    def copy_file(self, dest: str, src: str) -> str:
        """Copy via a unique sibling temp file + atomic replace.

        A crash mid-write leaves the old file intact; the temp name is unique per copy, so it can
        never land on another deployed artifact that happens to be called `<name>.tmp`.
        """
        data = Path(src).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        parent = Path(dest).parent
        fd, tmp = tempfile.mkstemp(dir=str(parent), prefix=Path(dest).name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            try:  # mkstemp creates 0600; keep the destination's own mode where there is one
                os.chmod(tmp, stat.S_IMODE(Path(dest).stat().st_mode))
            except OSError:
                os.chmod(tmp, 0o644)
            os.replace(tmp, dest)  # atomic on one volume; keeps the old file if this raises
        except OSError:
            Path(tmp).unlink(missing_ok=True)
            raise
        return digest


@dataclass(frozen=True)
class Executor:
    fs: DeviceFS
    park_root: str
    stamp: str = ""

    def _park_path(self, dest: str) -> str:
        """A path that preserves the destination's structure under this run's stamp.

        The old scheme used `Path(dest).name`, so parking a second `SKILL.md` (ten skills share
        that basename) silently overwrote the first backup — a park must never lose data. Mirroring
        the source path keeps one backup per destination, and the `~n` suffix guarantees no
        overwrite even if two destinations ever map to the same place.
        """
        stamp = self.stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
        path = Path(dest)
        parts = list(path.parts)
        if path.anchor:  # "C:\\" / "/" — keep the drive as a directory, drop the separator
            anchor = path.anchor.strip("\\/:").replace(":", "")
            parts = ([anchor] if anchor else []) + parts[1:]
        base = Path(self.park_root) / stamp
        candidate = base.joinpath(*parts)
        n = 2
        while self.fs.exists(str(candidate)):
            candidate = base.joinpath(*parts[:-1], f"{parts[-1]}~{n}")
            n += 1
        return str(candidate)

    def park(self, dest: str, reason: str = "") -> Optional[str]:
        """Move `dest` into the park root (never delete). Returns the parked path, or None."""
        if not self.fs.exists(dest):
            return None
        parked_to = self._park_path(dest)
        self.fs.move(dest, parked_to)
        return parked_to

    def apply(self, action: Action) -> ApplyResult:
        kind = action.kind
        target: Target = action.target

        if kind == "noop":
            return ApplyResult(action, "noop", action.reason)
        if kind == "commit":
            return ApplyResult(action, "noop", f"commit required: {action.reason}")
        if kind == "ask":
            return ApplyResult(action, "refused", action.reason)

        if kind not in ("deploy", "relink", "park-deploy"):
            raise ExecutorError(f"unsupported action {kind!r}")

        dest, src = target.dest, target.src
        parked_to = None

        if kind == "park-deploy":
            parked_to = self._park_path(dest)
            if self.fs.exists(dest):
                self.fs.move(dest, parked_to)
        elif kind == "relink":
            if self.fs.exists(dest):
                self.fs.remove_link(dest)
        elif self.fs.exists(dest):
            raise ExecutorError(
                f"refusing to deploy over an existing destination without parking: {dest}"
            )

        if not self.fs.exists(src) and not Path(src).exists():
            raise ExecutorError(f"source is missing, nothing to deploy: {src}")

        self.fs.ensure_parent(dest)
        if target.mode == "link":
            self.fs.make_link(dest, src)
        else:
            written = self.fs.copy_file(dest, src)
            expected = written or hashlib.sha256(Path(src).read_bytes()).hexdigest()
            actual = hashlib.sha256(Path(dest).read_bytes()).hexdigest()
            if actual != expected:
                raise ExecutorError(
                    f"copy did not land intact: {dest} (sha256 {actual[:12]} != {expected[:12]}) — "
                    f"the destination is untrustworthy; re-run deploy after checking the disk")

        return ApplyResult(action, "applied", action.reason, parked_to, (str(dest),))
