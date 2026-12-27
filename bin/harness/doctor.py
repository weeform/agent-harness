"""Harness doctor — pre-flight checks the skills rely on (ported from the retired cfg.py).

Seven content guardrails, because each catches a failure that renders *successfully*:

1. **memory pointers** must use the `{{ref:...}}` slot:
   `~/.claude/memory/x.md` and bare `memory/x.md` dangle on the opencode side, where Tier-1
   memory is inlined into AGENTS.md and Tier-2 does not exist in the live tree.
2. **no command syntax in non-rendered zones** (skills, support assets): command syntax belongs
   to the surfaces the shell projects for commands; in a non-markdown asset a `/user:x` there
   ships unprojected on every agent.
3. **no custom command shadowing a built-in**: opencode/claude silently replace built-ins.
4. **artifact refs stay inside the agent's own build tree**: a projection that did not happen, or
   a `<home>/scripts/x` this adapter never deploys, only fails when that one command runs.
5. **skill references are declared**: a backticked name next to the word "skill" that is not a
   `canonical/skills/` directory (the `subagents` vs `subagent-delegation` class) renders fine
   on every agent and only fails when a session tries to load the skill.
6. **command references are registered**: a `/user:<id>` with no command file projects to a
   slash command that does not exist, on every agent (`harness.lint`). A command is its namespace
   and its stem together, so a file outside `canonical/commands/user/` is reported here as well.
7. **model-facing text orders no user-only command**: the entry, the memory modules, the role
   agents and the skills are read as instructions, so an order to run a command the model
   cannot invoke is dead on arrival.

The last two are build errors as well; `doctor` lists them with the file and line of a
reference, or the path of a command file.

Five more make up the twelve: PyYAML present, the manifest and adapters load, device values
declared through `{{env:…}}` slots, a build fingerprint that is not stale, and a resolved
`WORK_AREA_DEFAULT` that the workspace's own registry (`areas.toml`) actually knows — a value
copied from the other machine bakes cleanly and misfiles every new artifact silently. When the
registry is absent that last check does not run: it is reported as unchecked (`SKIP`), never as
a failure and never as `OK`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

__all__ = ["Check", "check_device_area_registered", "run"]

MEMORY_POINTER_RE = re.compile(r"(?<![\w./-])memory/[a-z0-9-]+\.md|~/\.claude/memory/")
TEXT_SUFFIXES = (".md", ".yaml", ".yml", ".json", ".sh", ".py", ".mjs", ".js", ".toml", ".txt")


@dataclass(frozen=True)
class Check:
    """One pre-flight check. `ok` decides the exit code. `checked` says whether the check ran at
    all: one that could not run is `ok` — it found nothing wrong — and not `checked`: it vouches
    for nothing, and the CLI prints it as SKIP rather than OK."""

    name: str
    ok: bool
    detail: str = ""
    checked: bool = True


def _repo(repo_root: Path) -> dict:
    import yaml

    return yaml.safe_load((repo_root / "manifest.yaml").read_text(encoding="utf-8"))


def _adapters(repo_root: Path, manifest: dict) -> dict:
    import yaml

    out = {}
    for agent, entry in (manifest.get("agents") or {}).items():
        if not entry.get("enabled"):
            continue
        path = repo_root / str(entry["adapter"]).strip()
        out[agent] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return out


def _files(root: Path):
    if not root.exists():
        return
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            yield path


def check_memory_pointers(repo_root: Path, manifest: dict) -> Check:
    content = manifest["content"]
    zones = [content["principles"]["entry"], content["principles"]["memory_dir"],
             content["skills_dir"], content["commands_dir"], content["agents_dir"]]
    zones += list(content.get("support") or [])
    hits = []
    for zone in zones:
        root = repo_root / str(zone).strip()
        for path in ([root] if root.is_file() else _files(root) or []):
            if not path.is_file():
                continue
            for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if MEMORY_POINTER_RE.search(line):
                    hits.append(f"{path.relative_to(repo_root).as_posix()}:{lineno}: {line.strip()[:100]}")
    return Check("memory pointers are repo paths", not hits, "\n".join(hits))


def check_command_syntax_in_verbatim_zones(repo_root: Path, manifest: dict, ids: set) -> Check:
    content = manifest["content"]
    zones = [content["skills_dir"]] + list(content.get("support") or [])
    if not ids:
        return Check("non-rendered zones carry no command syntax", True, "no commands registered")
    id_alt = "|".join(re.escape(i) for i in sorted(ids))
    from harness.lint import GLUED

    pattern = re.compile(r"(?<![A-Za-z0-9_/])/user:[a-z0-9-]+(?!" + GLUED + r")"
                         r"|(?<![A-Za-z0-9_/.])/(?:" + id_alt + r")(?![A-Za-z0-9_./-])")
    hits = []
    for zone in zones:
        for path in _files(repo_root / str(zone).strip()) or []:
            for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if pattern.search(line):
                    hits.append(f"{path.relative_to(repo_root).as_posix()}:{lineno}: {line.strip()[:100]}")
    return Check("non-rendered zones carry no command syntax", not hits, "\n".join(hits))


def check_builtin_clashes(manifest: dict, adapters: dict, ids: set) -> Check:
    clashes = []
    for agent, adapter in adapters.items():
        reserved = {str(x).strip() for x in ((adapter.get("commands") or {}).get("reserved") or [])}
        hit = sorted(ids & reserved)
        if hit:
            clashes.append(f"{agent}: {', '.join(hit)}")
    return Check("no command shadows a built-in", not clashes, "\n".join(clashes))


ENV_LEFTOVER_RE = ("$WORKSPACE", "$WORK_AREA_DEFAULT", "$CONFIG_REPO")
SCRIPT_SUFFIXES = (".sh", ".py", ".ps1")  # scripts may legitimately hold bash/py variables

SKILL_NAME_TOKEN_RE = re.compile(r"`/?([a-z0-9][a-z0-9-]*)`")
# Three anchored shapes, each carrying its own "skill" word — anything else (a Tier-2 memory
# module listed after "floor module", a bare name in prose) is not a skill declaration:
SKILL_PAREN_LIST_RE = re.compile(r"\bskills?\s*\(([^)]*)\)")          # skill (`a`, `b`)
SKILL_DASH_LIST_RE = re.compile(r"\bskills?\s*[—:]\s*([^—]*)")        # skills — `a`, `b`
SKILL_BEFORE_WORD_RE = re.compile(                                    # the `a` / the `a` and `b` skill(s)
    r"\bthe\s+((?:`/?[a-z0-9][a-z0-9-]*`(?:\s*(?:,|and)\s*)*)+)\s*skills?\b")


def check_artifact_refs(repo_root: Path, adapters: dict) -> Check:
    """Rendered artifacts must only point inside their own agent's build tree.

    Both failures here render "successfully", which is why they need a gate:
    - **another agent's root** (`~/.claude/...` inside the opencode tree): the projection never
      happened, so the command writes to, or executes, a path that does not exist for that agent;
    - **`<home>/scripts/<name>` this adapter does not deploy**: the command calls a script that
      was never copied, and the failure only shows up when someone runs that one command.
    """
    from harness.renderer import build_tree

    tree = build_tree(repo_root, adapters)
    homes = {agent: str((adapter.get("home_dir") or "")).rstrip("/")
             for agent, adapter in adapters.items()}
    homes = {agent: home for agent, home in homes.items() if home}
    hits = []
    for agent in sorted(adapters):
        prefix = f"build/{agent}/"
        own = homes.get(agent)
        for rel, text in sorted(tree.items()):
            if not rel.startswith(prefix):
                continue
            for other, home in sorted(homes.items()):
                if other == agent:
                    continue
                for match in re.finditer(re.escape(home) + "/", text):
                    line = text.count("\n", 0, match.start()) + 1
                    hits.append(f"{rel}:{line}: references {home}/ (the {other} root)")
            if not own:
                continue
            for match in re.finditer(re.escape(own) + r"/scripts/([A-Za-z0-9._-]+)", text):
                name = match.group(1)
                if f"{prefix}scripts/{name}" not in tree:
                    line = text.count("\n", 0, match.start()) + 1
                    hits.append(f"{rel}:{line}: {own}/scripts/{name} is not deployed by {agent}")
    return Check("artifact references stay inside the agent build", not hits, "\n".join(hits))


def check_skill_references(repo_root: Path, manifest: dict, adapters: dict = None) -> Check:
    """Names presented as skills must exist under canonical/skills/ or be projected skills.

    A stale or renamed skill name (writing `subagents` for the `subagent-delegation` skill)
    renders successfully on every agent; the failure only appears when a session follows the
    pointer and the skill does not load. The check only looks at shapes that declare a skill
    by name — a paren/dash list after the word "skill(s)", or "the `x` [and `y`] skill(s)" —
    so Tier-2 memory modules listed as "floor module (`error-recovery`, …)" companions stay
    out of scope. Memory stems are deliberately NOT whitelisted: the live bug that created
    this guard (`subagents`) collides with the memory module `subagents.md`. Scanned zones
    are the render faces: entry, memory, commands, agents.
    """
    content = manifest["content"]
    skills_dir = repo_root / str(content["skills_dir"]).strip()
    declared = {p.name for p in skills_dir.iterdir() if p.is_dir()} if skills_dir.is_dir() else set()
    # Adapters may project canonical agent cards as skills (`role-<agent>`): those names are
    # legitimately declared even though they have no canonical/skills/ directory. The prefix is
    # required — without one the projection would admit bare `engineer`/`architect`/`pm`/
    # `researcher`, exactly the typo class this guard exists to catch. Known limit: the union is
    # zone-agnostic, so a role name written in a *shared* module passes here even though adapters
    # without the projection never deploy it.
    agents_dir = repo_root / str(content["agents_dir"]).strip()
    for adapter in (adapters or {}).values():
        spec = adapter.get("agents") or {}
        if str(spec.get("projection") or "file") == "role-skill":
            prefix = str(spec.get("name_prefix") or "")
            if not prefix:
                continue
            declared |= {prefix + p.stem for p in agents_dir.glob("*.md")}
    if not declared:
        return Check("skill references are declared", True, "no skills registered")
    zones = [content["principles"]["entry"], content["principles"]["memory_dir"],
             content["commands_dir"], content["agents_dir"]]
    patterns = (SKILL_PAREN_LIST_RE, SKILL_DASH_LIST_RE, SKILL_BEFORE_WORD_RE)
    hits = []
    for zone in zones:
        root = repo_root / str(zone).strip()
        for path in ([root] if root.is_file() else _files(root) or []):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            lineno = 1
            for para in text.split("\n\n"):
                for pattern in patterns:
                    for match in pattern.finditer(para):
                        group = match.group(1)
                        for token in SKILL_NAME_TOKEN_RE.finditer(group):
                            name = token.group(1)
                            if name in declared:
                                continue
                            line = (lineno + para.count("\n", 0, match.start())
                                    + group.count("\n", 0, token.start()))
                            hits.append(f"{path.relative_to(repo_root).as_posix()}:{line}: "
                                        f"`{name}` is not a skill in {str(content['skills_dir']).strip()}")
                lineno += para.count("\n") + 2
    return Check("skill references are declared", not hits, "\n".join(hits))


def check_env_leftovers(repo_root: Path, manifest: dict) -> Check:
    """Device values must be written `{{env:NAME}}`; a literal `$NAME` ships unresolved."""
    content = manifest["content"]
    zones = [content["principles"]["entry"], content["principles"]["memory_dir"],
             content["skills_dir"], content["commands_dir"], content["agents_dir"]]
    zones += list(content.get("support") or [])
    hits = []
    for zone in zones:
        root = repo_root / str(zone).strip()
        for path in ([root] if root.is_file() else _files(root) or []):
            if not path.is_file() or path.suffix in SCRIPT_SUFFIXES:
                continue
            for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                for name in ENV_LEFTOVER_RE:
                    if name in line:
                        hits.append(f"{path.relative_to(repo_root).as_posix()}:{lineno}: {name} (use {{{{env:{name[1:]}}}}} or {{{{ref:}}}})")
    return Check("device values use {{env:...}} slots", not hits, "\n".join(hits))


def _registered_areas(registry: Path):
    """Area ids from the workspace's `areas.toml` — see `harness.areas` (shared with device_env,
    which needs the same candidates; both must treat an unreadable registry as "cannot verify")."""
    from harness.areas import registered_areas

    return registered_areas(registry)


def check_device_area_registered(repo_root: Path) -> Check:
    """The baked `WORK_AREA_DEFAULT` must be an area the workspace registry actually knows.

    A typo, or the other machine's value (`personal` on the work box), bakes cleanly: every
    rendered mention looks fine and the error only appears when a new artifact is filed into a
    directory that is not an area. `areas.toml` lives in the workspace repo — a soft dependency,
    so an absent registry is skipped, not failed. Known limit: a *registered* value carried over
    from the other machine passes; this catches what is not an area at all.
    """
    from harness.renderer import load_vars, resolve_device_values

    device = resolve_device_values(load_vars(Path(repo_root)))
    area = device.get("WORK_AREA_DEFAULT")
    if not area:
        return Check("device area is registered", False,
                     "WORK_AREA_DEFAULT is unset — declare paths.work_area_default in "
                     "state/vars.local.yaml (or export WORK_AREA_DEFAULT)")
    value, source = area
    workspace = (device.get("WORKSPACE") or (None,))[0]
    if not workspace:
        return Check("device area is registered", False,
                     f"WORK_AREA_DEFAULT={value} ({source}) but WORKSPACE is unset — "
                     "cannot locate the areas.toml registry")
    registry = Path(workspace).expanduser() / "areas.toml"
    if not registry.is_file():
        return Check("device area is registered", True,
                     f"{registry.as_posix()} not found (soft dependency) — {value} ({source}) unchecked",
                     checked=False)
    try:
        registered = _registered_areas(registry)
    except RuntimeError as exc:  # cannot verify ≠ verified: never report this as a pass
        return Check("device area is registered", False,
                     f"{registry.as_posix()}: {exc} — cannot verify "
                     f"WORK_AREA_DEFAULT={value} ({source})")
    if value not in registered:
        return Check("device area is registered", False,
                     f"WORK_AREA_DEFAULT={value} ({source}) is not in {registry.as_posix()} — "
                     f"registered: {', '.join(registered) or 'none'}")
    return Check("device area is registered", True,
                 f"{value} ({source}) ∈ {registry.as_posix()}")


def run(repo_root: Path) -> list:
    try:
        import yaml  # noqa: F401
    except ImportError:
        return [Check("PyYAML available", False, "pip install pyyaml")]
    manifest = _repo(repo_root)
    adapters = _adapters(repo_root, manifest)
    commands_dir = repo_root / str(manifest["content"]["commands_dir"]).strip()
    ids = {p.stem for p in commands_dir.rglob("*.md")}

    checks = [Check("PyYAML available", True), Check("manifest + adapters load", True)]
    checks.append(check_memory_pointers(repo_root, manifest))
    checks.append(check_command_syntax_in_verbatim_zones(repo_root, manifest, ids))
    checks.append(check_builtin_clashes(manifest, adapters, ids))
    checks.append(check_skill_references(repo_root, manifest, adapters))
    checks.append(check_env_leftovers(repo_root, manifest))
    checks.append(check_device_area_registered(repo_root))

    # Static checks on instruction text. `build` refuses on these, so when they fail the tree
    # cannot be rendered and the artifact check is reported as not run instead of skipped.
    from harness.lint import misplaced_commands, unknown_command_refs, user_only_imperatives

    unknown = unknown_command_refs(repo_root) + misplaced_commands(repo_root)
    checks.append(Check("command references are registered", not unknown, "\n".join(unknown)))
    dead = user_only_imperatives(repo_root)
    checks.append(Check("model-facing text orders no user-only command", not dead, "\n".join(dead)))
    if unknown or dead:
        checks.append(Check("artifact references stay inside the agent build", False,
                            "not checked — build refuses on the static-check failures above"))
    else:
        try:
            checks.append(check_artifact_refs(repo_root, adapters))
        except Exception as exc:  # noqa: BLE001 — doctor reports; it never dies on a build error
            checks.append(Check("artifact references stay inside the agent build", False,
                                f"not checked — the build cannot run: {exc}"))

    from harness.fingerprint import verify

    fresh, detail = verify(repo_root, agents=sorted(adapters))
    checks.append(Check("build is fresh", fresh, detail))
    return checks
