"""CLI (L3) — the only place that wires ports to policies.

Commands:
    build [--dry-run] [--agent A ...] [--out DIR]   canonical + adapters → build/<agent>/ ("render" is an alias)
    doctor                                          12 pre-flight checks; SKIP for one that could not run; writes nothing
    status [--agent A ...] [--json]                 observe → plan, print per-target verdicts; with --json
                                                    the plan as JSON and nothing else; writes nothing
    diff [--agent A ...]                            build/<agent> ↔ live; writes nothing
    deploy --agent A (--dry-run | --apply) [--record] [--park-...]

Scope: content axis only. Settings entries that need template rendering
(`${vars}` / `${secrets}`) are not deployed by this engine, so a variant-based
settings block is skipped instead of being half-deployed.

`build` writes under `build/` only — or, with `--out DIR`, under `DIR/build/`; `doctor`, `status`
and `diff` write nothing.
A link — a symlink or a junction — is a leaf of every tree the engine lists, which are `build/`
and the owned entries in live: a target, a fingerprint entry and an orphan scan name a link at
its own path and never what it points at. Nothing is written through one in `build/`: `build`,
`deploy` and `status` are refused while the build tree of the agent they name holds one. In live,
a link on a destination's path is parked first — moved as the link it is — and without
`--park-links` `deploy` refuses, and `status` names the link and exits with 1. The live root
itself and the build inputs are the user's placement: a link there is not second-guessed.
`deploy --apply` is the only path to a live directory, and there it writes through
`harness.executor` only. The contract is documented in ARCHITECTURE.md (§2, §5).
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

if __package__ in (None, ""):  # `python bin/harness/cli.py` → make the package importable
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.inspector import LocalFS, StatusInspector, is_link, list_tree, walk_tree
from harness.ledger import Ledger, LedgerError
from harness.planner import Action, Observed, Target, plan, summarise

__all__ = ["build_targets", "main", "status_report"]

DEFAULT_REPO = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Row:
    target: Target
    observed: Observed
    action: Action


def expand(path: str, home: Path) -> str:
    text = str(path).strip()
    if text == "~" or text.startswith("~/"):
        text = str(home) + text[1:]
    # posix separators: ledger keys recorded by the old engine use them, and Windows accepts them
    return os.path.normpath(text).replace(os.sep, "/")


def _settings_entries(adapter: dict) -> list:
    spec = adapter.get("settings")
    if not spec:
        return []
    if isinstance(spec, dict):
        if "variants" in spec:
            return []  # M8: template variants need ${vars}/${secrets} rendering
        return [spec]
    return [entry for entry in spec if isinstance(entry, dict)]


def build_targets(
    agent: str,
    adapter: dict,
    repo_root: Path = DEFAULT_REPO,
    home: Optional[Path] = None,
    axis: str = "content",
) -> list:
    """Map the complete build tree onto live: build/<agent>/<rel> → <home_dir>/<rel> (D7).

    `entries` is the ownership allowlist; anything else under home_dir is not ours.
    """
    home = Path(home or Path.home())
    repo_root = Path(repo_root)
    if axis not in ("all", "content"):
        return []  # settings axis is out of scope (D6)

    root = repo_root / "build" / agent
    home_dir = str(adapter.get("home_dir") or "").strip()
    if not home_dir:
        raise ValueError(f"adapter {agent!r} has no home_dir — refusing to invent a deploy root "
                         f"(an empty root would write into the current directory)")
    live_root = expand(home_dir, home)
    entries = set()
    for target in adapter.get("targets") or []:
        entries.update(str(name) for name in (target.get("entries") or []))

    out = []
    for top in sorted(entries):
        for f in _entry_files(root / top):
            rel = f.relative_to(root).as_posix()
            out.append(Target(agent=agent, kind=top, src=str(f), dest=f"{live_root}/{rel}", mode="copy", axis="content"))
    return out


def _entry_files(path: Path) -> list:
    """The build files an adapter entry names: the entry itself when it is a file, else the files
    below it. A link is not an entry's content: the build never writes one, and `build`, `deploy`
    and `status` all refuse a tree of theirs that holds one (ARCHITECTURE.md §2)."""
    if is_link(path):
        return []
    if path.is_file():
        return [path]
    return list_tree(path)[0] if path.is_dir() else []


def _links_in_build_tree(root: Path, agents: Iterable, top_level: bool = True) -> list:
    """Links in a build tree, as far as a command's business goes: the tree's root always; at its
    top level, every link when `top_level` is set — the build removes its leftovers there — and
    otherwise only the root of a named agent; below that, the trees of `agents`. The tree of an
    agent a command does not name is not that command's to judge. Names are compared as Windows
    compares them, so a directory spelled in another case is seen. Raises `OSError` when the root,
    or a directory under a named agent, cannot be read: what was not seen cannot be vouched for."""
    if is_link(root):
        return [root]
    if not root.exists():
        return []
    mine = {os.path.normcase(str(agent)) for agent in agents}
    found = []
    with os.scandir(root) as top:  # a root that cannot be read raises here
        for entry in top:
            path = Path(entry.path)
            named = os.path.normcase(entry.name) in mine
            if is_link(path):
                if named or top_level:
                    found.append(path)
            elif named and entry.is_dir(follow_symlinks=False):
                found += list_tree(path, strict=True)[1]
    return sorted(found)


def _prune(root: Path, keep: set) -> None:
    """Remove from `build/<agent>/` what the build no longer produces: every file not in `keep`,
    then the directories left empty — the agent's own directory excepted. The tree is read without
    entering a link: a link is neither removed nor walked into, and a directory that holds only a
    link is not empty."""
    folders = []
    for here, _dirs, files, _links in walk_tree(root):
        for stale in files:
            if stale.resolve() not in keep:
                stale.unlink()
        if here != root:
            folders.append(here)
    for folder in reversed(folders):  # deepest first
        if not any(folder.iterdir()):
            folder.rmdir()


def status_report(targets: Iterable, ledger: Ledger, fs=None) -> list:
    fs = fs or LocalFS()
    inspector = StatusInspector(fs)
    rows = []
    for t in targets:
        record = ledger.get_deploy(t.agent, t.dest)
        desired = fs.file_hash(t.src) if t.mode == "copy" else None
        obs = inspector.inspect(t, record=record, desired_hash=desired)
        rows.append(Row(t, obs, plan(t, obs)))
    return rows


def _out_lands(repo_root: Path, out: str) -> str:
    """Where `--out` writes, once resolved: "in-place" (the repository's own build tree, reached
    through a relative path or a link as well as directly), "inside" (within that tree, where
    nothing would ever prune or vouch for what lands there) or "elsewhere"."""
    written = (Path(out) / "build").resolve()
    own = (repo_root / "build").resolve()
    if written == own:
        return "in-place"
    return "inside" if own in written.parents else "elsewhere"


def _load_adapters(repo_root: Path) -> dict:
    import yaml

    manifest = yaml.safe_load((repo_root / "manifest.yaml").read_text(encoding="utf-8"))
    out = {}
    for agent, entry in (manifest.get("agents") or {}).items():
        if not entry.get("enabled"):
            continue
        out[agent] = yaml.safe_load((repo_root / entry["adapter"]).read_text(encoding="utf-8"))
    return out


def _print_rows(rows: list, verbose: bool) -> dict:
    for row in rows:
        a = row.action
        marker = "=" if a.kind == "noop" else "!"
        print(f"  {marker} {a.kind:12s} {row.target.agent:9s} {row.target.dest}")
        if a.kind != "noop" or verbose:
            print(f"      {a.reason}")
    return summarise([r.action for r in rows])


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(prog="harness", description="content-axis deploy pipeline (M7b)")
    ap.add_argument("--repo", default=str(DEFAULT_REPO))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_status = sub.add_parser("status", help="observe + plan, no writes")
    p_status.add_argument("--agent", action="append")
    p_status.add_argument("--axis", default="content", choices=["all", "content"])
    p_status.add_argument("--json", action="store_true")
    p_status.add_argument("-v", "--verbose", action="store_true")

    p_deploy = sub.add_parser("deploy", help="apply the plan (requires --agent)")
    p_deploy.add_argument("--agent", action="append")
    p_deploy.add_argument("--dry-run", action="store_true", default=False)
    p_deploy.add_argument("--apply", action="store_true")
    p_deploy.add_argument("--park-unmanaged", action="store_true",
                          help="take over unmanaged destinations: park them, then deploy the copy")
    p_deploy.add_argument("--park-orphans", action="store_true",
                          help="park live files inside owned directories that build no longer produces")
    p_deploy.add_argument("--park-links", action="store_true",
                          help="park link/junction ancestors before copying (needed once per device)")
    p_deploy.add_argument("--force", action="store_true",
                          help="deploy even when the build fingerprint is stale")
    p_deploy.add_argument("--record", action="store_true",
                          help="update the ledger (migrates it to schema 2 — old cfg.py stops reading it)")
    p_deploy.add_argument("--area",
                          help="device default area to persist into the user environment "
                               "(prompts when unset and stdin is a terminal)")
    p_deploy.add_argument("--no-env", action="store_true",
                          help="skip the device-area environment step")
    p_deploy.add_argument("--axis", default="content", choices=["all", "content"])

    p_doctor = sub.add_parser("doctor", help="pre-flight: content guardrails + build freshness")
    p_doctor.add_argument("--json", action="store_true")

    p_diff = sub.add_parser("diff", help="compare build/<agent> with live (read-only)")
    p_diff.add_argument("--agent", action="append")
    p_diff.add_argument("--all", action="store_true", help="list every differing path, not just a sample")
    p_diff.add_argument("--json", action="store_true")

    p_render = sub.add_parser("render", aliases=["build"], help="regenerate build/ artifacts (alias: build)")
    p_render.add_argument("--agent", action="append")
    p_render.add_argument("--dry-run", action="store_true")
    p_render.add_argument("--out", default=None,
                          help="write under this directory instead of the repo, for inspection; it "
                               "must not resolve inside the repo's own build tree")

    args = ap.parse_args(argv)
    if getattr(args, "cmd", None) == "build":   # alias
        args.cmd = "render"
    repo_root = Path(args.repo)

    adapters = _load_adapters(repo_root)
    adapters_all = adapters

    if args.cmd == "doctor":
        from harness.doctor import run as run_doctor

        checks = run_doctor(repo_root)
        for check in checks:
            label = "FAIL" if not check.ok else "OK" if check.checked else "SKIP"
            print(f"  {label:<4} {check.name}")
            if (not check.ok or not check.checked) and check.detail:
                for line in check.detail.splitlines():
                    print(f"        {line}")
        return 0 if all(c.ok for c in checks) else 1

    if args.cmd == "diff":
        # Named apart from `harness.planner.summarise`, which the status branch below uses: a
        # local import of the same name would shadow it for the whole of `main`.
        from harness.diff import report, summarise as summarise_states

        agents_to_diff = args.agent or sorted(adapters)
        missing_home = [a for a in agents_to_diff
                        if not str((adapters[a] or {}).get("home_dir") or "").strip()]
        if missing_home:
            print(f"adapter(s) without home_dir: {', '.join(missing_home)} — refusing to diff "
                  f"against the current directory", file=sys.stderr)
            return 2
        total = 0
        for agent in agents_to_diff:
            adapter = adapters[agent]
            live_root = Path(expand(str(adapter.get("home_dir") or ""), Path.home()))
            entries = [str(n) for target in adapter.get("targets") or [] for n in (target.get("entries") or [])]
            rows = report(repo_root / "build" / agent, live_root, entries)
            ignore = tuple(adapter.get("ignore_orphans") or ())
            if ignore:
                rows = [r for r in rows if not (r.state == "orphan" and r.rel.startswith(ignore))]
            summary = summarise_states(rows)
            print(f"\n[{agent}] build/{agent} -> {live_root.as_posix()}  {summary}")
            for state in ("differs", "missing", "orphan"):
                items = [r for r in rows if r.state == state]
                if not items:
                    continue
                show = items if args.all else items[:6]
                print(f"  {state} ({len(items)}):")
                for r in show:
                    print(f"    {r.rel}" + (f" — {r.detail}" if r.detail else ""))
                if len(items) > len(show):
                    print(f"    … {len(items) - len(show)} more (use --all)")
            total += len(rows)
        return 0 if total else 1

    if args.cmd == "render":
        from harness.document import DocumentError
        from harness.renderer import build_tree, load_vars, resolve_device_values
        from harness.shell import ShellError

        device = resolve_device_values(load_vars(repo_root))
        if device:
            print("device: " + ", ".join(f"{name}={value} ({source})"
                                         for name, (value, source) in sorted(device.items())))
        try:
            files = build_tree(repo_root, adapters, agents=args.agent)
        except (ShellError, DocumentError) as exc:
            # a render that must not ship — an unresolvable slot, a failed static check or a
            # malformed agent marker: say why, and write nothing
            print(f"build refused: {exc}", file=sys.stderr)
            return 2
        # `--out` is judged by where it resolves, not by the flag. The repo's own build tree —
        # reached through a relative path or a link as well — is the repo's build: pruning and
        # the fingerprint follow the tree, or a rewrite through `--out` would keep vouching for
        # files that were built from other inputs. Inside that tree, nothing would ever prune
        # or vouch for what lands there.
        in_place = not args.out
        if args.out and not args.dry_run:
            lands = _out_lands(repo_root, args.out)
            if lands == "inside":
                print(f"build refused: --out {args.out} resolves inside the repository's own build tree "
                      f"({(repo_root / 'build').resolve().as_posix()}) — omit --out to build in place",
                      file=sys.stderr)
                return 2
            in_place = lands == "in-place"
            if in_place:
                print(f"note: --out {args.out} resolves to the repository's own build tree — building in place")
        built = args.agent or sorted(adapters)
        try:
            links = _links_in_build_tree(Path(args.out or repo_root) / "build", built)
        except OSError as exc:
            print(f"build refused: its tree cannot be read — {exc} — the build writes into that "
                  "tree and prunes it, so it reads all of the tree first", file=sys.stderr)
            return 2
        if links:
            # The build writes into this tree and prunes it. Through a link both land somewhere
            # else — the write overwrites and the prune deletes what the link points at — so the
            # tree is read once, following nothing, before the first file is written. A dry run
            # is refused too: what it would preview is a build that does not happen.
            print("build refused: its tree holds a link, and the build would write or prune through "
                  f"it — {', '.join(p.as_posix() for p in links[:3])} — remove the link and build "
                  "again", file=sys.stderr)
            return 2
        changed = 0
        for rel, text in sorted(files.items()):
            path = Path(args.out or repo_root) / rel
            same = path.exists() and path.read_text(encoding="utf-8") == text
            if not same:
                changed += 1
                print(f"  ~ {rel}")
                if not args.dry_run:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    # 显式 LF：产物字节不能依赖平台，否则 Windows 上每次 build 都脏
                    with open(path, "w", encoding="utf-8", newline="\n") as fh:
                        fh.write(text)
        if not args.dry_run and in_place:
            # build/ is generated: drop files that are no longer produced (never touches live)
            for leftover in sorted((repo_root / "build").glob("*")):
                if leftover.is_file() and leftover.name != ".fingerprint.json":
                    leftover.unlink()
            for agent in built:
                root = repo_root / "build" / agent
                keep = {(repo_root / rel).resolve() for rel in files if rel.startswith(f"build/{agent}/")}
                _prune(root, keep)
            from harness.fingerprint import write as write_fingerprint

            write_fingerprint(repo_root, agents=built, produced=files)
        print(f"built {len(files)} file(s); changed: {changed}")
        return 0

    # ---- deploy ----
    if args.cmd == "deploy":
        from harness.fingerprint import verify as verify_fingerprint

        if args.apply and args.dry_run:
            # Both flags together used to execute: `apply` alone decided, and `--dry-run`
            # was never read again after the "pass one of them" check.
            print("deploy: --dry-run and --apply exclude each other — pass one, not both",
                  file=sys.stderr)
            return 2
        if not args.agent:
            print("deploy requires --agent <id> (a bare deploy is a hard error by design, R3)", file=sys.stderr)
            return 2
        if not (args.apply or args.dry_run):
            print("deploy: pass --dry-run to preview or --apply to execute", file=sys.stderr)
            return 2
        if not getattr(args, "no_env", False):
            # Deploy is the device-onboarding moment: the env var is what `{{env:...}}` and the
            # workspace's `area.py` actually read, and a `state/vars.local.yaml` value alone
            # never reaches either (2026-11-06). Runs *before* the freshness gate on purpose —
            # a fresh device may have no usable build at all, and that must not block the one
            # step that makes area routing work. Asks before writing; `--area` wins.
            from harness.device_env import sync_area

            code = sync_area(repo_root, desired=getattr(args, "area", None), apply=args.apply,
                             interactive=sys.stdin.isatty() and not getattr(args, "area", None))
            if code:
                return code
        try:
            stray = _links_in_build_tree(repo_root / "build", args.agent, top_level=False)
        except OSError as exc:
            print(f"deploy refused: the build tree cannot be read — {exc} "
                  "(--force does not override this)", file=sys.stderr)
            return 2
        if stray:
            # Not a stale tree that --force may carry past: the build refuses this one outright,
            # and a deploy that enumerated it would leave whole entries out of live without a word.
            print("deploy refused: the build tree holds a link — "
                  f"{', '.join(p.as_posix() for p in stray[:3])} — remove the link and build again "
                  "(--force does not override this)", file=sys.stderr)
            return 2
        fresh, detail = verify_fingerprint(repo_root, agents=args.agent)
        if not fresh and not getattr(args, "force", False):
            print(f"{detail} (deploy refuses a stale build; pass --force to override)", file=sys.stderr)
            return 2
    ledger = Ledger.load(repo_root / "state" / "deploy-manifest.json")
    agents = args.agent or sorted(adapters)

    missing_home = [a for a in agents if a in adapters
                    and not str((adapters[a] or {}).get("home_dir") or "").strip()]
    if missing_home:
        print(f"adapter(s) without home_dir: {', '.join(missing_home)} — refusing to project onto "
              f"the current directory", file=sys.stderr)
        return 2

    if args.cmd == "status":
        try:
            stray = _links_in_build_tree(repo_root / "build", agents, top_level=False)
        except OSError as exc:
            print(f"status refused: the build tree cannot be read — {exc}", file=sys.stderr)
            return 2
        if stray:
            # A row is built from what `build_targets` lists, and it lists nothing through a link:
            # a report made from this tree would leave the entry out without a word, and exit 0.
            print("status refused: the build tree holds a link — "
                  f"{', '.join(p.as_posix() for p in stray[:3])} — remove the link and build again",
                  file=sys.stderr)
            return 2

    rows = []
    for agent in agents:
        if agent not in adapters:
            print(f"unknown agent {agent!r}", file=sys.stderr)
            return 2
        axis = getattr(args, "axis", "all")
        rows.extend(status_report(build_targets(agent, adapters[agent], repo_root, axis=axis), ledger))

    if args.cmd == "deploy":
        live_roots = {a: Path(expand(str(adapters_all[a].get("home_dir") or ""), Path.home())) for a in agents}

        def _rebuild():
            return [row for a in agents for row in status_report(
                build_targets(a, adapters_all[a], repo_root, axis="content"), ledger)]

        return _deploy(rows, ledger, repo_root, apply=args.apply, record=args.record,
                       force=getattr(args, "force", False),
                       park_links=getattr(args, "park_links", False),
                       park_unmanaged=getattr(args, "park_unmanaged", False),
                       park_orphans=getattr(args, "park_orphans", False),
                       live_roots=live_roots, rebuild=_rebuild,
                       adapters_ignore={a: tuple(adapters_all[a].get("ignore_orphans") or ()) for a in agents})

    summary = summarise([r.action for r in rows])
    ahead = sorted({link for row in rows for link in _link_ancestors(
        Path(expand(str(adapters[row.target.agent].get("home_dir") or ""), Path.home())),
        row.target.dest)})
    for link in ahead:
        # The rows behind a link say `noop` where the content there already equals the build's,
        # and an all-`noop` plan reads as "nothing to do" — while a deploy is refused on that
        # link until `--park-links` parks it. The plan stays as it is; the link is named beside it.
        print(f"! link {link} — on a destination's path: a deploy is refused until --park-links "
              "parks it", file=sys.stderr)
    if args.json:
        # The whole output: a caller that parses it must not find the per-target lines and the
        # summary after the closing bracket.
        print(json.dumps(
            [{"agent": r.target.agent, "dest": r.target.dest, "kind": r.action.kind,
              "reason": r.action.reason} for r in rows], indent=2, ensure_ascii=False))
    else:
        _print_rows(rows, args.verbose)
        print(f"\nsummary: {summary}")
    return 0 if set(summary) <= {"noop"} and not ahead else 1


def _link_ancestors(live_root: Path, dest: str) -> list:
    """The link between the live root and the destination that a copy would be written through:
    copying through one would write into its target (e.g. into canonical/), so it must be parked
    first. Where links are nested it is the one nearest the live root. The others are reached only
    through it — parking one of them would already be acting on what it leads to — and once it is
    parked the destination is absent and they are out of the path."""
    found = []
    path = Path(dest).parent
    root = Path(live_root)
    while path != root and root in path.parents:
        if is_link(path):
            found[:] = [str(path)]
        path = path.parent
    return found


def _link_note(path: Path) -> str:
    """What a dry run says about a link it would park: the link moves, nothing through it."""
    if not is_link(path):
        return ""
    return f" — a {'symlink' if path.is_symlink() else 'junction'}: the link is moved, not what it points at"


def _deploy(rows: list, ledger: Ledger, repo_root: Path, apply: bool, record: bool = False,
            force: bool = False, park_links: bool = False, park_unmanaged: bool = False,
            park_orphans: bool = False, live_roots: dict = None, rebuild=None,
            adapters_ignore: dict = None) -> int:
    from harness.executor import Executor, LocalDeviceFS

    if not rows:
        print("nothing to deploy: the build produced no targets — check that build/<agent> exists "
              "and the adapter's entries list is non-empty", file=sys.stderr)
        return 2

    live_roots = live_roots or {}

    def _behind(row) -> list:
        if row.target.agent not in live_roots:
            # No live root known is not "no link in the way": a deploy that cannot look must not go
            # on. That is a caller's mistake, not a state of the tree.
            raise ValueError(f"no live root known for agent {row.target.agent!r}")
        return _link_ancestors(live_roots[row.target.agent], row.target.dest)

    blockers = sorted({link for row in rows for link in _behind(row)})
    if blockers and not park_links:
        # A dry run is refused the same way: with these flags there is no plan to preview, and a
        # preview that changed nothing and exited 0 would read as "nothing to do".
        print("refusing to copy through a link: " + ", ".join(blockers) +
              " (copying would write into the link target; pass --park-links to park them first)",
              file=sys.stderr)
        return 2

    pending_rows = [r for r in rows if r.action.kind in ("deploy", "relink", "park-deploy")]
    takeovers = [r for r in rows if r.action.kind == "ask"] if park_unmanaged else []

    orphans: list = []
    if park_orphans and live_roots:
        from harness.diff import report as _report

        # A link on a destination's path is `--park-links`' to park, before the plan is rebuilt —
        # not `--park-orphans`: parked again afterwards it would be counted twice, and once the
        # copy has made a real directory in its place, that directory would be taken away. The
        # report already says `differs` for it while the build has files below; this holds even
        # where the report would not.
        parked_first = {os.path.normcase(os.path.normpath(link)) for link in blockers}
        for agent, root in live_roots.items():
            owned = sorted({Path(r.target.dest).relative_to(root).parts[0]
                            for r in rows if r.target.agent == agent})
            ignore = tuple((adapters_ignore or {}).get(agent, ()))
            for item in _report(repo_root / "build" / agent, root, owned):
                if item.state != "orphan" or any(item.rel.startswith(p) for p in ignore):
                    continue
                target_path = str(root / item.rel)
                if os.path.normcase(os.path.normpath(target_path)) not in parked_first:
                    orphans.append(target_path)

    # Everything below writes to live: planned rows, unmanaged takeovers, parked links, and
    # parked orphans (which is why the orphan scan runs before the gate, not after it).
    writes = pending_rows or takeovers or blockers or orphans
    if apply and writes and not record:
        if pending_rows:
            what = f"{len(pending_rows)} change(s)"
        elif takeovers:
            what = f"{len(takeovers)} unmanaged takeover(s)"
        elif blockers:
            what = f"{len(blockers)} link(s) to park"
        else:
            what = f"{len(orphans)} orphan(s) to park"
        print(f"refusing to apply {what} without --record: the ledger would desync "
              f"and the next run would ask about destinations it just deployed "
              f"(--record migrates the ledger to schema 2; old cfg.py stops reading it)", file=sys.stderr)
        return 2

    executor = Executor(LocalDeviceFS(), park_root=str(repo_root / "state" / "parked"),
                        stamp=datetime.now().strftime("%Y%m%d-%H%M%S"))
    applied = parked = refused = pending = 0
    try:
        if apply and blockers:
            for link in blockers:
                where = executor.park(link, "replaced by copy deployment")
                parked += 1
                print(f"  park  {link} -> {where}")
                ledger.record_parked(stamp=executor.stamp, dest=link, parked_to=where,
                                     reason="link replaced by copy deployment")
            if rebuild is not None:
                rows = rebuild()
        elif blockers:
            # A dry run parks nothing, so it cannot rebuild the plan. It states both halves
            # instead of showing only rows of a tree the run is about to change.
            for link in blockers:
                pending += 1
                print(f"  ~ {'park-link':12s} {link}")
        for row in rows:
            if not apply and blockers:
                link = next(iter(_behind(row)), None)
                if link:
                    # Once that link is parked the destination is absent, so the row the rebuilt
                    # plan holds is a deploy — whatever the tree behind the link plans today.
                    pending += 1
                    print(f"  ~ {'deploy':12s} {row.target.dest} — behind {link}, parked first")
                    continue
            if row.action.kind in ("noop", "commit"):
                continue
            if row.action.kind == "ask":
                if not park_unmanaged:
                    refused += 1
                    print(f"  ! ask         {row.action.target.dest} — {row.action.reason}")
                    continue
                if not apply:
                    # The plan is the review surface: with the flag that will take the
                    # destination over, the preview shows it, counted as a change, not as `asked`.
                    # `takeover`, not `park-deploy`: that is the planner's verdict for a managed
                    # destination that drifted.
                    pending += 1
                    print(f"  ~ {'takeover':12s} {row.action.target.dest} — {row.action.reason}")
                    continue
                where = executor.park(row.action.target.dest, "legacy takeover")
                parked += 1
                print(f"  park  {row.action.target.dest} -> {where}")
                row = Row(target=row.target, observed=row.observed,
                          action=Action("deploy", row.target, "legacy takeover"))
            if not apply:
                pending += 1
                print(f"  ~ {row.action.kind:12s} {row.action.target.dest}")
                continue
            result = executor.apply(row.action)
            if result.status == "applied":
                applied += 1
                if result.parked_to:
                    parked += 1
                    ledger.record_parked(stamp=executor.stamp, dest=row.action.target.dest,
                                         parked_to=result.parked_to, reason=row.action.reason)
                entry = {"kind": row.action.target.mode, "source": row.action.target.src}
                if row.action.target.mode == "copy":
                    from harness.inspector import LocalFS as _FS

                    entry["sha"] = _FS().file_hash(row.action.target.src)
                ledger.set_deploy(row.action.target.agent, row.action.target.dest, entry)
        if apply:
            for target_path in orphans:
                where = executor.park(target_path, "orphan: not produced by build")
                if not where:
                    continue  # gone with something parked ahead of it
                parked += 1
                print(f"  park  {target_path} -> {where}")
                ledger.record_parked(stamp=executor.stamp, dest=target_path, parked_to=where,
                                     reason="orphan: not produced by build")
        else:
            # A dry-run must show what would be parked — otherwise the only way to learn the
            # orphan list is to run --apply (the plan, not the report, is the review surface).
            for target_path in orphans:
                pending += 1
                print(f"  ~ {'park':12s} {target_path}{_link_note(Path(target_path))}")
    finally:
        # Persist what already happened even if a later file fails — otherwise live and the
        # ledger disagree, which is exactly the desync --record is meant to prevent.
        if apply and record and (applied or parked):
            ledger.save(backup=True)

    if apply:
        print(f"\nchanges: {applied} | parked: {parked} | asked: {refused} | total: {len(rows)}")
    else:
        print(f"\nwould change: {pending} | asked: {refused} | total: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
