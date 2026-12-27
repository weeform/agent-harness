"""Persist the device default area into the *user* environment (deploy step).

`{{env:WORK_AREA_DEFAULT}}` prefers the process environment, and the workspace's `area.py`
reads nothing but the environment. A value that lives only in `state/vars.local.yaml` therefore
never reaches `area.py`: builds bake it, runtime never sees it (verified 2026-11-06 — the name
was unset at User/Machine scope and in both shells, so `area.py`'s default branch was dead code).

This module is the single writer. It asks which area this device defaults to (candidates come
from the workspace registry, the suggestion from `paths.work_area_default`), compares that with
what the user environment already holds, and only then writes. Nothing here invents a value:
an unknown area is a hard error, an existing *different* value needs an explicit choice.

Registry membership is not device intent — `areas.toml` is the same file on every machine, so a
legal value carried over from the other box looks fine (the blind spot DESIGN §10.3 names). The
comparison that matters is against this device's `paths.work_area_default`; a mismatch prompts
when a human is present and warns when deploy is agent-driven.

Scope: Windows writes `HKCU\\Environment` and broadcasts `WM_SETTINGCHANGE`; POSIX keeps an
`export ...` line in `~/.profile` (login shells — best effort, no rc hunting). Either way the
change reaches **new sessions only** — the running process keeps its environment, so callers
must not claim the value is live yet.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

__all__ = ["AREA_ENV", "PosixProfileEnv", "WindowsUserEnv", "user_env", "sync_area"]

AREA_ENV = "WORK_AREA_DEFAULT"
ENV_SCOPE = "user env"


class WindowsUserEnv:
    """`HKCU\\Environment` — what `setx` writes, minus its 1024-character truncation."""

    SCOPE = "Windows user environment"

    def __init__(self, name: str = AREA_ENV) -> None:
        self.name = name

    def get(self) -> str | None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                value, _kind = winreg.QueryValueEx(key, self.name)
        except OSError:
            return None
        text = str(value).strip()
        return text or None

    def set(self, value: str) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, self.name, 0, winreg.REG_SZ, value)
        _broadcast_change()


class PosixProfileEnv:
    """`export NAME=value` in `~/.profile` — best effort, no shell-specific rc hunting."""

    SCOPE = "~/.profile (login shells)"

    def __init__(self, name: str = AREA_ENV, path: Path | str | None = None) -> None:
        self.name = name
        self.path = Path(path) if path else Path.home() / ".profile"

    def _pattern(self) -> re.Pattern:
        return re.compile(rf"^\s*export\s+{re.escape(self.name)}=(.*)$")

    def get(self) -> str | None:
        if not self.path.is_file():
            return None
        value = None
        for line in self.path.read_text(encoding="utf-8").splitlines():
            hit = self._pattern().match(line)
            if hit:
                value = hit.group(1).strip().strip('"').strip("'").strip() or None
        return value

    def set(self, value: str) -> None:
        line = f"export {self.name}={value}"
        lines = self.path.read_text(encoding="utf-8").splitlines() if self.path.is_file() else []
        matches = [index for index, old in enumerate(lines) if self._pattern().match(old)]
        if matches:
            # One line wins at source time: keep the first position, drop the rest — leaving
            # duplicates means `get()` (last match) and the shell (last match) disagree with
            # what we just wrote.
            lines[matches[0]] = line
            for index in reversed(matches[1:]):
                del lines[index]
        else:
            lines.append(f"# {ENV_SCOPE}: device default area")
            lines.append(line)
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def user_env(name: str = AREA_ENV):
    """The persistent store for this platform."""
    return WindowsUserEnv(name) if os.name == "nt" else PosixProfileEnv(name)


def _broadcast_change() -> None:
    """Tell running shells the environment changed. A blocked broadcast must not fail the
    write — the registry value is already committed, so this is best effort."""
    try:
        import ctypes

        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(
            0xFFFF, 0x001A, 0, ctypes.c_wchar_p("Environment"), 0x0002, 5000,
            ctypes.byref(result))
    except Exception:  # noqa: BLE001 - display refresh only
        pass


def _ask_area(ids: list[str], suggested: str | None, current: str | None, ask) -> str | None:
    """Numbered candidates. Enter = current when it is valid (never overwrite by reflex),
    else the `state/vars.local.yaml` value; 0 skips."""
    print(f"  device default area {AREA_ENV} — where new artifacts land:")
    for index, area in enumerate(ids, 1):
        marks = []
        if area == current:
            marks.append("current")
        if area == suggested:
            marks.append("state/vars.local.yaml")
        suffix = f"   <- {', '.join(marks)}" if marks else ""
        print(f"    {index}) {area}{suffix}")
    keep = "keep current" if current else "leave unset"
    print(f"    0) skip ({keep})")
    default = current if current in ids else (suggested if suggested in ids else None)
    tail = f", Enter = {default}" if default else ""
    try:
        raw = ask(f"  choose [1-{len(ids)}{tail}, 0 = skip]: ").strip()
    except EOFError:
        return None
    if not raw:
        return default
    if raw == "0":
        return None
    if raw.isdigit() and 1 <= int(raw) <= len(ids):
        return ids[int(raw) - 1]
    if raw in ids:
        return raw
    print(f"    ! ignored invalid choice {raw!r}")
    return None


def sync_area(
    repo_root: Path,
    *,
    desired: str | None = None,
    apply: bool = False,
    interactive: bool = False,
    store=None,
    ask=input,
) -> int:
    """Compare the user environment with the intended device area and write on request.

    Returns 0 for "nothing to do / done / skipped", 2 only for a hard error (unknown area, a
    write that fails, or a write that does not read back). A skipped or unchecked step is not
    an error: the workspace is a soft dependency and deploy must keep working on a device that
    has no clone yet.
    """
    from harness.areas import registered_areas
    from harness.renderer import load_vars, resolve_device_values

    store = store or user_env()
    scope = getattr(store, "SCOPE", ENV_SCOPE)
    values = load_vars(Path(repo_root))
    device = resolve_device_values(values)
    workspace = (device.get("WORKSPACE") or (None, ""))[0]
    suggestion = str((values.get("paths") or {}).get("work_area_default") or "").strip() or None

    print("  device area:")
    if not workspace:
        print("    unchecked: WORKSPACE is unset — cannot locate areas.toml")
        return 0
    registry = Path(str(workspace)).expanduser() / "areas.toml"
    if not registry.is_file():
        print(f"    unchecked: {registry.as_posix()} not found (soft dependency)")
        return 0
    try:
        ids = registered_areas(registry)
    except RuntimeError as exc:
        print(f"    unchecked: {exc}")
        return 0
    if not ids:
        print(f"    unchecked: {registry.as_posix()} lists no areas")
        return 0

    current = store.get()

    if desired is not None and desired not in ids:
        print(f"    FAIL unknown area {desired!r} — registered: {', '.join(ids)}", file=sys.stderr)
        return 2

    target = desired
    if target is None and current in ids and (not suggestion or current == suggestion):
        print(f"    = {AREA_ENV}={current} ({scope})")
        return 0
    if target is None and interactive:
        target = _ask_area(ids, suggestion, current, ask)
        if target is None:
            print("    = no change")
            return 0
    if target is None:
        hint = f"--area <id> (registered: {', '.join(ids)})"
        if not current:
            print(f"    ! {AREA_ENV} is unset — pass {hint}")
        elif current not in ids:
            print(f"    ! {AREA_ENV}={current} is not a registered area — pass {hint}")
        else:
            print(f"    ! {AREA_ENV}={current} differs from paths.work_area_default="
                  f"{suggestion} — pass {hint} to change it, or align state/vars.local.yaml")
        return 0

    if target == current:
        print(f"    = {AREA_ENV}={current} ({scope})")
        return 0

    before = current or "unset"
    if not apply:
        print(f"    ~ {AREA_ENV}: {before} -> {target} (dry-run)")
        return 0

    try:
        store.set(target)
    except OSError as exc:
        print(f"    FAIL writing {AREA_ENV}: {exc}", file=sys.stderr)
        return 2
    after = store.get()
    if after != target:
        print(f"    FAIL wrote {AREA_ENV}={target} but read back {after!r}", file=sys.stderr)
        return 2
    print(f"    ~ {AREA_ENV}: {before} -> {target} ({scope}; new sessions only — "
          f"this session keeps its old environment)")
    return 0
