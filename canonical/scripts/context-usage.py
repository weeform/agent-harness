#!/usr/bin/env python3
"""Report current OpenCode context usage via the local V2 API.

Why this exists: OpenCode has no built-in context command, but the server exposes
everything needed — the active session, per-message token counts, and the
model's context limit. This turns them into the same report shape the
check-context command uses for Claude.

Usage: context-usage.py [--session ses_…] [--json]
Exit: 0 ok, 1 could not measure.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

# Windows npm shims: "opencode" alone resolves to a PowerShell script, which
# CreateProcess cannot start. Prefer the .cmd/.exe shim that subprocess can run.
OPENCODE = shutil.which("opencode") or "opencode"

# Alert thresholds, shared with the check-context command
CAUTION, WARNING, CRITICAL = 80.0, 90.0, 95.0


def api(path: str) -> dict:
    proc = subprocess.run([OPENCODE, "api", "get", path], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"`opencode api get {path}` failed: {proc.stderr.strip() or proc.stdout.strip()}")
    try:
        return json.loads(proc.stdout)["data"]
    except (json.JSONDecodeError, KeyError) as exc:
        raise RuntimeError(f"unexpected API payload for {path}: {exc}") from exc


def pick_session(explicit: str | None) -> str:
    if explicit:
        return explicit
    # The shell tool exports the caller's session id. Without it, a subagent run
    # or a second window makes "most recently updated" report someone else's
    # numbers — plausible-looking and therefore easy to trust.
    env_sid = (os.environ.get("OPENCODE_SESSION_ID") or "").strip()
    if env_sid:
        return env_sid
    active = api("/api/session/active")
    ids = list(active) if isinstance(active, dict) else [s["id"] for s in active]
    if not ids:
        raise RuntimeError("no active OpenCode session")
    if len(ids) == 1:
        return ids[0]

    def session_info(sid: str) -> dict:
        return api(f"/api/session/{sid}")

    # Subagent sessions carry a `parent`; their usage is not the caller's.
    infos = {sid: session_info(sid) for sid in ids}
    roots = [sid for sid in ids if not infos[sid].get("parent")]
    candidates = roots or ids

    def updated(sid: str) -> int:
        return int((infos[sid].get("time") or {}).get("updated", 0))

    picked = max(candidates, key=updated)
    if len(candidates) > 1:
        print(f"context-usage: {len(candidates)} root session(s) active and "
              f"OPENCODE_SESSION_ID is unset — reporting {picked}; pass --session <id> "
              f"to choose explicitly", file=sys.stderr)
    return picked


def context_tokens(messages: list[dict]) -> tuple[int, str]:
    """Tokens of the last assistant turn = what the model currently holds."""
    for msg in reversed(messages):
        if msg.get("type") != "assistant" or "tokens" not in msg:
            continue
        t = msg["tokens"]
        cache = t.get("cache") or {}
        used = (t.get("input", 0) + cache.get("read", 0) + cache.get("write", 0)
                + t.get("output", 0))
        return used, msg.get("id", "?")
    raise RuntimeError("no assistant message with token counts yet (send a prompt first)")


def main(argv: list[str]) -> int:
    explicit = None
    as_json = False
    args = iter(argv)
    for arg in args:
        if arg == "--session":
            explicit = next(args, None)
            if not explicit:
                print("--session needs a value (ses_…)", file=sys.stderr)
                return 2
        elif arg == "--json":
            as_json = True
        else:
            print(f"unknown argument: {arg}", file=sys.stderr)
            return 2

    try:
        sid = pick_session(explicit)
        session = api(f"/api/session/{sid}")
        model = session.get("model") or {}
        provider, model_id = model.get("providerID", "?"), model.get("id", "?")
        used, _ = context_tokens(api(f"/api/session/{sid}/context"))

        catalog = api("/api/model")
        entry = next((m for m in catalog
                      if m.get("providerID") == provider and m.get("modelID") == model_id), None)
        if entry is None:
            raise RuntimeError(f"model {provider}/{model_id} not found in the catalog")
        limit = int(entry.get("limit", {}).get("context", 0))
        if limit <= 0:
            raise RuntimeError(f"model {provider}/{model_id} reports no context limit")
    except RuntimeError as exc:
        print(f"context-usage: {exc}", file=sys.stderr)
        return 1

    pct = used * 100.0 / limit
    if pct >= CRITICAL:
        status, advice = "CRITICAL", "Stop work immediately, checkpoint first."
    elif pct >= WARNING:
        status, advice = "WARNING", "Strongly suggest checkpointing now."
    elif pct >= CAUTION:
        status, advice = "CAUTION", "Consider wrapping up or checkpointing soon."
    else:
        status, advice = "NORMAL", "Continue working normally."
    remaining = max(limit - used, 0)

    if as_json:
        print(json.dumps({"session": sid, "model": f"{provider}/{model_id}", "used": used,
                          "limit": limit, "remaining": remaining,
                          "percent": round(pct, 1), "status": status}, indent=2))
        return 0

    print("Context Usage Report")
    print("====================")
    print(f"Usage: {used:,}/{limit:,} ({pct:.1f}%)")
    print(f"Status: {status}")
    print(f"Remaining: {remaining:,} tokens")
    print(f"Session: {sid}  Model: {provider}/{model_id}")
    print()
    print(advice)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
