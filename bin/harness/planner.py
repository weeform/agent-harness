"""Deploy decision layer (L2) — `plan(target, observed) -> Action`.

Pure by construction: no imports beyond dataclasses/typing, no filesystem, no clock, no env.
The whole point is that "what to do about this destination" is decided in exactly one table
(M3), so a fix cannot migrate the problem to another code path.

States (R1) and actions:

| observed                                             | action       |
|------------------------------------------------------|--------------|
| skipped by device (settings only)                     | noop         |
| absent                                                | deploy       |
| never managed by cfg, has content                     | ask          |
| managed, link correct, source drift                   | commit       |
| managed, link correct, no drift                       | noop         |
| managed, link missing/wrong                           | relink       |
| managed, copy hash mismatch / link replaced by content| park-deploy  |
| managed dir with foreign entries (mixed)              | ask          |
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence

__all__ = ["Action", "Observed", "PlanStep", "PlannerError", "Target", "plan", "plan_all"]

MODES = ("link", "copy")
AXES = ("content", "settings")
ACTION_KINDS = ("noop", "deploy", "relink", "park-deploy", "commit", "ask")


class PlannerError(Exception):
    """Malformed input (never an IO problem — this layer does no IO)."""


@dataclass(frozen=True)
class Target:
    """One deployable unit, already resolved to an absolute destination."""

    agent: str
    kind: str
    src: str
    dest: str
    mode: str
    axis: str = "content"

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise PlannerError(f"unknown mode {self.mode!r} (expected one of {MODES})")
        if self.axis not in AXES:
            raise PlannerError(f"unknown axis {self.axis!r} (expected one of {AXES})")


@dataclass(frozen=True)
class Observed:
    """What the destination looks like right now (collected by the caller, not by this layer)."""

    exists: bool = False
    is_link: bool = False
    link_target: Optional[str] = None
    desired_hash: Optional[str] = None
    recorded_hash: Optional[str] = None
    actual_hash: Optional[str] = None  # what the live file contains right now
    managed: bool = False  # recorded in the ledger as deployed by us
    foreign_entries: tuple = ()
    skipped: bool = False  # device-level skip of a settings entry


@dataclass(frozen=True)
class Action:
    kind: str
    target: Target
    reason: str = ""

    def __post_init__(self) -> None:
        if self.kind not in ACTION_KINDS:
            raise PlannerError(f"unknown action {self.kind!r} (expected one of {ACTION_KINDS})")


@dataclass(frozen=True)
class PlanStep:
    action: Action


def _link_is_correct(target: Target, state: Observed) -> bool:
    if not state.is_link or not state.link_target:
        return False
    return _normalise(state.link_target) == _normalise(target.src)


EXTENDED_PREFIX = "//?/"


def _normalise(path: str) -> str:
    """Canonical comparison form: forward slashes, no trailing slash, no Windows extended prefix.

    `os.readlink()` on Windows returns `\\\\?\\C:\\...` for links created with an absolute target;
    that prefix is a transport detail, not a different destination.
    """
    text = str(path).replace("\\", "/")
    if text.startswith(EXTENDED_PREFIX):
        text = text[len(EXTENDED_PREFIX):]
    return text.rstrip("/").lower()


def plan(target: Target, state: Observed, content_drift: bool = False) -> Action:
    """Single decision point. Order of checks IS the precedence (see module docstring)."""

    if state.skipped:
        return Action("noop", target, "skipped by device")

    if not state.exists:
        return Action("deploy", target, "destination absent")

    if not state.managed:
        return Action("ask", target, "destination exists but was never managed by cfg — "
                                      "migration question, not drift")

    if state.foreign_entries:
        listed = ", ".join(sorted(state.foreign_entries)[:5])
        return Action("ask", target, f"mixed: {len(state.foreign_entries)} foreign entr"
                                     f"{'y' if len(state.foreign_entries) == 1 else 'ies'} inside a "
                                     f"managed directory ({listed})")

    if target.mode == "link":
        if not _link_is_correct(target, state):
            return Action("relink", target, "recorded link is missing or points elsewhere")
        if content_drift:
            return Action("commit", target, "source changed under a correct link — commit, don't redeploy")
        return Action("noop", target, "link already correct")

    # copy
    if state.is_link:
        return Action("park-deploy", target, "managed copy was replaced by a link")
    if state.actual_hash and state.desired_hash and state.actual_hash != state.desired_hash:
        return Action("park-deploy", target, "live content differs from the desired artifact")
    if state.desired_hash and state.recorded_hash and state.desired_hash != state.recorded_hash:
        return Action("park-deploy", target, "recorded hash differs from the desired artifact")
    return Action("noop", target, "copy content already matches")


def plan_all(pairs: Iterable[tuple]) -> list:
    """Plan a batch, preserving input order (determinism over parallelism)."""
    out = []
    for item in pairs:
        if len(item) == 3:
            target, state, drift = item
        else:
            target, state = item
            drift = False
        out.append(plan(target, state, drift))
    return out


def summarise(actions: Sequence[Action]) -> dict:
    counts: dict = {}
    for a in actions:
        counts[a.kind] = counts.get(a.kind, 0) + 1
    return counts
