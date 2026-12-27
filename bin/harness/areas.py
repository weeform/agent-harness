"""Reading the workspace area registry (`<workspace>/areas.toml`) — a soft dependency.

The workspace may not be cloned on a fresh device, so every caller treats a missing registry
as "unchecked", never as "this area does not exist". Two consumers need the same parse:
`doctor` (is the *baked* value a real area?) and `device_env` (which areas may this device
default to?), so the parse lives here instead of in either of them.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["registered_areas"]


def registered_areas(registry: Path) -> list[str]:
    """Area ids from the workspace's `areas.toml` (tomllib — the file is real TOML, not a
    format this repo owns; a regex would drift silently).

    Raises RuntimeError with a specific reason: "cannot read the registry" and "the registry has
    an unexpected shape" must not be reported as "this area is not registered", which is what a
    blank list would look like.
    """
    try:
        import tomllib
    except ImportError as exc:  # the engine's Python floor is 3.11 because of this gate
        raise RuntimeError("reading areas.toml needs tomllib (Python 3.11+)") from exc
    try:
        data = tomllib.loads(Path(registry).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"unreadable areas.toml: {exc}") from exc
    areas = data.get("area")
    if not isinstance(areas, list):
        raise RuntimeError("unexpected areas.toml shape: expected [[area]] blocks")
    return [str(area.get("id")) for area in areas if isinstance(area, dict) and area.get("id")]
