"""Bookkeeping layer (L2) — `Ledger`, schema 2, four partitions.

Decision (b), 2026-11-02: the new format is **not** readable by the old engine. Consequences the
code must therefore respect:

- `migrate_v1()` is a pure function; callers decide when to write.
- `save(backup=True)` copies the previous file to `<name>.bak` before replacing (never destroys).
- Unknown `schema` is a hard error — a future format must never be silently rewritten into this one.

Layout:

    schema: 2
    render.content.{inputs,outputs}      # content axis: what fed it, what came out
    render.settings.{inputs,outputs}     # device axis: kept apart so pruning one never touches the other
    derived: {config_repo}               # engine-resolved values (neither input nor output)
    deploy: {<agent>: {<abs dest>: {kind, impl, source, sha, axis}}}
    parked: [{stamp, dest, parked_to, reason}]
"""

from __future__ import annotations

import copy
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

__all__ = ["Ledger", "LedgerError", "migrate_v1", "SCHEMA"]

SCHEMA = 2
AXES = ("content", "settings")


class LedgerError(Exception):
    """Corrupt or unsupported bookkeeping. Never repaired automatically."""


def _empty() -> dict:
    return {
        "schema": SCHEMA,
        "render": {
            "content": {"inputs": {}, "outputs": {}},
            "settings": {"inputs": {}, "outputs": {}},
        },
        "derived": {},
        "deploy": {},
        "parked": [],
    }


def migrate_v1(data: dict) -> dict:
    """Pure v1 → v2 conversion. Accepts an already-v2 document unchanged."""
    if not isinstance(data, dict):
        raise LedgerError("manifest is not an object")
    schema = data.get("schema")
    if schema == SCHEMA:
        return copy.deepcopy(data)
    if schema != 1:
        raise LedgerError(f"unsupported manifest schema {schema!r} (expected 1 to migrate, or {SCHEMA})")

    render = data.get("render") or {}
    out = _empty()
    out["render"]["content"]["inputs"] = dict(render.get("inputs") or {})
    out["render"]["content"]["outputs"] = dict(render.get("outputs") or {})
    out["render"]["settings"]["outputs"] = dict(render.get("rendered_settings") or {})
    out["derived"] = dict(render.get("derived") or {})
    out["deploy"] = copy.deepcopy(data.get("deploy") or {})
    out["parked"] = copy.deepcopy(data.get("parked") or [])
    return out


@dataclass
class Ledger:
    path: Path
    data: dict

    # -- io ---------------------------------------------------------------- #

    @classmethod
    def load(cls, path) -> "Ledger":
        p = Path(path)
        if not p.exists():
            return cls(p, _empty())
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise LedgerError(f"{p}: not valid JSON: {exc}") from exc
        return cls(p, migrate_v1(raw))

    def save(self, backup: bool = False) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        if backup and self.path.exists():
            shutil.copy2(self.path, self.path.with_name(self.path.name + ".bak"))
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, self.path)  # atomic: readers never see a half-written manifest

    # -- render bookkeeping ------------------------------------------------ #

    def render(self, axis: str) -> dict:
        if axis not in AXES:
            raise LedgerError(f"unknown axis {axis!r}")
        return self.data["render"][axis]

    def record_input(self, axis: str, key: str, sha: str) -> None:
        self.render(axis)["inputs"][key] = sha

    def record_output(self, axis: str, key: str, sha: str) -> None:
        self.render(axis)["outputs"][key] = sha

    def prune(self, axis: str, keep: Sequence[str]) -> dict:
        """Drop produced artifacts that are no longer expected — this axis only."""
        section = self.render(axis)["outputs"]
        keep_set = set(keep)
        removed = {k: v for k, v in section.items() if k not in keep_set}
        for key in removed:
            del section[key]
        return removed

    # -- deploy bookkeeping ------------------------------------------------ #

    def get_deploy(self, agent: str, dest: str) -> Optional[dict]:
        return (self.data["deploy"].get(agent) or {}).get(dest)

    def set_deploy(self, agent: str, dest: str, record: dict) -> None:
        self.data["deploy"].setdefault(agent, {})[dest] = record

    def drop_deploy(self, agent: str, dest: str) -> Optional[dict]:
        return (self.data["deploy"].get(agent) or {}).pop(dest, None)

    # -- parked bookkeeping ------------------------------------------------ #

    def record_parked(self, *, stamp: str, dest: str, parked_to: str, reason: str = "") -> None:
        self.data["parked"].append(
            {"stamp": stamp, "dest": dest, "parked_to": parked_to, "reason": reason}
        )
