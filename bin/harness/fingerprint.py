"""Build fingerprint — makes "forgot to build" impossible to deploy by mistake (D7).

`build/` is generated and untracked, so git can no longer tell you it is stale. This module
hashes every build input and stores the result inside the build tree; `deploy` refuses to run
when the current inputs hash differently.

Scope of the fingerprint is both ends of a build. What it *reads* — `manifest.yaml`,
`canonical/`, `adapters/`, `vars.yaml`, `state/vars.local.yaml`, and the device values those
resolve to. And what it *wrote*: the hash of every file the build put under `build/<agent>/`, so
a tree that was edited, added to or pruned by hand afterwards is refused as well. A link found
there is refused the same way, at its own path and without being followed: the build writes
files, never links. Equal inputs prove only that nobody changed the sources; they say nothing
about the files about to be deployed. `state/` records are excluded.

It is a consistency record, not a signature: it is written into `build/` itself, so it guards
against mistakes — a forgotten rebuild, a file dropped into the tree — not against someone who
edits the fingerprint along with the tree.

Device values are hashed, not their source: `{{env:...}}` prefers the process environment over the
files (2026-11-04), so two shells that resolve to the same values produce the same tree. A build
whose env resolved `work/acme` and a shell that would resolve `personal` are a genuine
mismatch — deploy refuses instead of shipping a tree baked for another device.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from harness.inspector import is_link, list_tree

__all__ = ["FINGERPRINT_NAME", "compute", "write", "verify"]

FINGERPRINT_NAME = ".fingerprint.json"
INCLUDE_DIRS = ("canonical", "adapters")
INCLUDE_FILES = ("manifest.yaml", "vars.yaml", "state/vars.local.yaml")
DEVICE_INPUT = "@device"  # not a path: the resolved `{{env:...}}` values (see _device_digest)


def _files(repo_root: Path):
    for name in INCLUDE_DIRS:
        root = repo_root / name
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                yield path
    for rel in INCLUDE_FILES:
        path = repo_root / rel
        if path.is_file():
            yield path


def _device_values(repo_root: Path) -> dict:
    """The values `{{env:...}}` resolved to in this shell — env is a build input now."""
    from harness.renderer import env_map_from_vars, load_vars

    return env_map_from_vars(load_vars(repo_root))


def _device_digest(repo_root: Path) -> str:
    """Hash those values (not their source: env-vs-file agreement must not read as stale)."""
    payload = json.dumps(_device_values(repo_root), sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute(repo_root: Path) -> dict:
    repo_root = Path(repo_root)
    out = {}
    for path in _files(repo_root):
        rel = path.relative_to(repo_root).as_posix()
        out[rel] = _digest(path)
    out[DEVICE_INPUT] = _device_digest(repo_root)
    return out


def write(repo_root: Path, agents=None, produced=()) -> dict:
    """Write the fingerprint after a build. `produced` are the repo-relative paths the build wrote."""
    repo_root = Path(repo_root)
    data = {"schema": 2, "agents": sorted(agents or []), "inputs": compute(repo_root),
            # the values behind `@device`, so a mismatch can name what differs instead of a hash
            "device": _device_values(repo_root),
            # read back from disk: what will be deployed is what is there, not what was intended
            "outputs": {rel: _digest(repo_root / rel) for rel in sorted(produced)}}
    path = repo_root / "build" / FINGERPRINT_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return data


def _device_mismatch(recorded: dict, repo_root: Path) -> str:
    """Name the device values that differ — `@device` alone is not actionable."""
    built = recorded or {}
    shell = _device_values(repo_root)
    parts = [f"{name}: build={built.get(name, 'unset')} shell={shell.get(name, 'unset')}"
             for name in sorted(set(built) | set(shell)) if built.get(name) != shell.get(name)]
    return "; ".join(parts)


def _tree_state(repo_root: Path, data: dict) -> tuple:
    """(intact: bool, detail: str) — is `build/<agent>/` still, file for file, what the build wrote?

    Every file under a built agent's directory is compared with the recorded one: a file that
    was edited, one the build wrote and is now gone, and one nothing produced — which `deploy`
    would otherwise copy out like any other. A link counts as such a file, at its own path, and
    is not followed: the build writes files, never links, so one that is there was put there
    afterwards — and nothing in the engine now lists what it leads to. That begins with `build/`
    itself: a link there is judged first, since everything else is read through it. A directory
    that cannot be read counts the same way, `build/` included: whatever is under it was not seen.
    """
    tree = repo_root / "build"
    if is_link(tree):
        return False, (f"build/ is a {('symlink' if tree.is_symlink() else 'junction')} — the fingerprint "
                       "would vouch for whatever it leads to — remove the link and run `harness build`")
    try:
        with os.scandir(tree):
            pass
    except OSError as exc:
        return False, (f"build/ cannot be read ({exc}) — what is under it cannot be vouched for — make "
                       "it readable and run `harness build`")
    recorded = data.get("outputs")
    if recorded is None:
        return False, ("build/.fingerprint.json predates output tracking — run `harness build` "
                       "once to record the files this tree was built from")
    on_disk = {}
    links = []
    unreadable = []
    for agent in data.get("agents") or []:
        files, found = list_tree(repo_root / "build" / str(agent), errors=unreadable)
        links += found
        for path in files:
            on_disk[path.relative_to(repo_root).as_posix()] = path
    closed = sorted(Path(error.filename).relative_to(repo_root).as_posix() for error in unreadable)
    if closed:
        return False, (f"build/ holds a directory that cannot be read ({', '.join(closed[:3])}) — what is "
                       "under it cannot be vouched for — make it readable and run `harness build`")
    changed = sorted(rel for rel, path in on_disk.items() if rel in recorded and _digest(path) != recorded[rel])
    missing = sorted(set(recorded) - set(on_disk))
    extra = sorted(set(on_disk) - set(recorded))
    linked = sorted(path.relative_to(repo_root).as_posix() for path in links)
    if not (changed or missing or extra or linked):
        return True, ""
    counted = [f"{len(changed)} edited", f"{len(missing)} missing", f"{len(extra)} extra file(s)"]
    if linked:
        counted.append(f"{len(linked)} link(s)")
    sample = ", ".join((linked + changed + missing + extra)[:3])
    advice = ("remove the link and run `harness build`" if linked
              else "run `harness build` to restore the tree")
    return False, f"build/ was changed after the build ({', '.join(counted)}): {sample} — {advice}"


def verify(repo_root: Path, agents=None) -> tuple:
    """Return (fresh: bool, detail: str). A missing fingerprint means "never built"; one that cannot
    be read is reported as unreadable, never raised — a permission on `build/` is a state of the
    tree, not a crash of `doctor`.

    `agents` (when given) must match the set the build recorded: a build for one agent cannot
    vouch for another one's tree. Fresh means two things: the inputs hash as they did, and the
    tree under each built agent is still the one the build wrote.
    """
    repo_root = Path(repo_root)
    path = repo_root / "build" / FINGERPRINT_NAME
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return False, "build/.fingerprint.json is missing — run `harness build` first"
    except OSError as exc:
        return False, f"fingerprint unreadable: {exc}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return False, f"fingerprint unreadable: {exc}"
    recorded = data.get("inputs") or {}
    if agents is not None:
        built = sorted(str(a) for a in (data.get("agents") or []))
        wanted = sorted(str(a) for a in agents)
        if not set(wanted) <= set(built):
            missing = sorted(set(wanted) - set(built))
            return False, (f"build/.fingerprint.json was produced for {built or 'no agent'}, which does "
                           f"not cover {missing} — run `harness build` for them")
    current = compute(repo_root)
    if recorded == current:
        return _tree_state(repo_root, data)
    added = sorted(set(current) - set(recorded))
    removed = sorted(set(recorded) - set(current))
    changed = sorted(k for k in set(current) & set(recorded) if current[k] != recorded[k])
    if DEVICE_INPUT in added + removed + changed:
        built_device = data.get("device")
        if not built_device:
            return False, ("build/.fingerprint.json predates device-value tracking — run "
                           "`harness build` once to record the values this tree was baked with")
        diff = _device_mismatch(built_device, repo_root)
        return False, (f"the shell's device values differ from the build's ({diff}) — "
                       "`harness build` bakes them into the tree, so rebuild in the shell you "
                       "deploy from (or fix the env/vars.local.yaml disagreement)")
    detail = f"build is stale ({len(added)} new, {len(changed)} changed, {len(removed)} removed input(s))"
    sample = (added + changed + removed)[:3]
    if sample:
        detail += ": " + ", ".join(sample)
    return False, detail
