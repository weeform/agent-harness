"""Read-only inspector for the content layer — `python bin/harness/inspect_document.py <file>...`.

Prints what `harness.document` actually sees: frontmatter, slot declarations, sections,
node kinds, slot references and conditionals. Never writes anything.
"""

from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.document import (  # noqa: E402
    Conditional,
    Fence,
    SlotRef,
    Text,
    parse_document,
)


def report(path: Path, show_nodes: bool, strict: bool) -> int:
    text = path.read_text(encoding="utf-8")
    doc = parse_document(text, path=str(path), strict_slots=strict)
    print(f"\n=== {path.as_posix()}  ({len(text)}B, 无损={doc.to_text() == text})")
    if doc.frontmatter:
        print("  frontmatter:", ", ".join(k for k, _ in doc.frontmatter))
    print(f"  slots: {len(doc.slots)}", [f"{s.name}:{s.kind}" for s in doc.slots] or "")
    print(f"  sections: {len(doc.sections)}")
    for s in doc.sections:
        kinds = collections.Counter(type(n).__name__ for n in s.children)
        print(f"    [{s.level}] {s.id:30s} {len(s.raw):6d}B  {dict(kinds) if kinds else ''}")
        if show_nodes:
            for n in s.children:
                if isinstance(n, Conditional):
                    print(f"         └ conditional {sorted(n.agents)}: {len(n.raw)}B")
                elif isinstance(n, Fence):
                    print(f"         └ fence {n.info or '(none)'}: {len(n.raw)}B")
                elif isinstance(n, SlotRef):
                    print(f"         └ slot {n.name}={n.value}")
                elif isinstance(n, Text):
                    lines = n.raw.count("\n")
                    print(f"         └ text {len(n.raw)}B/{lines}l")
    refs = collections.Counter((r.name, r.value) for r in doc.slot_refs())
    if refs:
        print("  slot refs:", dict(refs))
    conds = [n for n in doc.iter_nodes() if isinstance(n, Conditional)]
    if conds:
        print("  conditionals:", collections.Counter(tuple(sorted(c.agents)) for c in conds))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="inspect harness.content parse result (read-only)")
    ap.add_argument("paths", nargs="+", help="markdown files to inspect")
    ap.add_argument("--nodes", action="store_true", help="also list each node inside a section")
    ap.add_argument("--strict", action="store_true", help="reject slot refs not declared in frontmatter")
    args = ap.parse_args()
    for raw in args.paths:
        try:
            report(Path(raw), args.nodes, args.strict)
        except Exception as exc:  # noqa: BLE001 - inspector surfaces the raw error
            print(f"\n=== {raw}\n  ERROR: {type(exc).__name__}: {exc}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
