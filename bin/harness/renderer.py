"""Build (L2) — canonical + adapters → a COMPLETE per-agent tree under `build/<agent>/`.

One rel path, two roots (D7):

    build/<agent>/<rel>   ──deploy(copy)──▶   <home_dir>/<rel>

so `deploy` never needs `canonical/` and what you review in `build/` is exactly what lands live.

Two production modes per file:
- **rendered** — commands, agents, and the entry composite (CLAUDE.md / AGENTS.md): frontmatter and
  command slots are projected by the shell.
- **verbatim** — memory modules, skills, support assets, scripts: authored layout (and frontmatter
  key order) is kept, but slots (`{{ref:}}`, `{{env:}}`, command refs) and agent blocks are still
  projected. A `{{ref:}}` whose target this adapter does not produce fails the build instead of
  shipping a dangling path.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Optional

from harness.document import parse_document
from harness.lint import misplaced_commands, unknown_command_refs, user_only_imperatives
from harness.shell import SectionMode, ShellError, shell_from_adapter

__all__ = ["build_tree", "command_rel", "env_map_from_vars", "load_tier1", "load_vars", "make_shell",
           "ref_map_for", "resolve_device_values", "role_skill_name", "shells_for"]

VAR_REF = re.compile(r"\$\{vars\.([A-Za-z0-9_.]+)\}")

# `{{env:NAME}}` allowlist (D10): the only device values content may reference.
# NAME -> (vars.yaml paths key, env names in precedence order). `WORK_AREA` is what older live
# claude settings still export (the committed variant templates export `WORK_AREA_DEFAULT`);
# accepting it means a build run in that session bakes the device's real area instead of
# whatever the local file happens to say. Sunset: converge the live settings env and the
# workspace's area.py on `WORK_AREA_DEFAULT`, then drop the alias.
DEVICE_ENV = {
    "WORKSPACE": ("workspace", ("WORKSPACE",)),
    "WORK_AREA_DEFAULT": ("work_area_default", ("WORK_AREA_DEFAULT", "WORK_AREA")),
}


def _deep_merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_vars(repo_root: Path) -> dict:
    import yaml

    data = yaml.safe_load((repo_root / "vars.yaml").read_text(encoding="utf-8")) or {}
    local = repo_root / "state" / "vars.local.yaml"
    if local.exists():
        data = _deep_merge(data, yaml.safe_load(local.read_text(encoding="utf-8")) or {})
    return data


def _lookup(values: dict, dotted: str):
    node = values
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(dotted)
        node = node[part]
    return node


def shells_for(agent: str, adapter: dict, repo_root: Path):
    """The composite mode is adapter data, not an `if agent == ...` branch."""
    renderer = str((adapter.get("entry") or {}).get("renderer") or "")
    if renderer == "thin-claude-md":
        return shell_from_adapter(agent, adapter, SectionMode(kind="import", template="@./memory/{name}.md"))
    if renderer == "flat-agents-md":
        return shell_from_adapter(agent, adapter, SectionMode(kind="inline"))
    return shell_from_adapter(agent, adapter, SectionMode(kind="none"))


def make_shell(repo_root: Path, agent: str, adapter: dict):
    """A fully wired shell: ref projection + inline titles + command namespace."""
    repo_root = Path(repo_root)
    commands_dir = repo_root / "canonical" / "commands"
    entry_path = repo_root / "canonical" / "principles" / "entry.md"
    shell, _modules, _entry = _context(
        repo_root, agent, adapter, commands_dir, entry_path,
        env_map_from_vars(load_vars(repo_root)), load_tier1(repo_root))
    return shell


def load_tier1(repo_root: Path) -> list:
    """The always-on memory order, declared in `manifest.yaml` (a build input).

    It used to be parsed out of the entry's numbered list, which meant maintainer metadata
    was rendered into every prompt. The list is content inventory, not something an agent
    needs to read: the modules themselves are what gets loaded.
    """
    import yaml

    repo_root = Path(repo_root)
    manifest = yaml.safe_load((repo_root / "manifest.yaml").read_text(encoding="utf-8")) or {}
    block = ((manifest.get("content") or {}).get("principles") or {})
    names = [str(n).strip() for n in (block.get("tier1") or []) if str(n).strip()]
    if not names:
        raise ValueError("manifest.yaml must declare content.principles.tier1 — the always-on "
                         "memory order is a build input, not a list in the entry")
    memory_dir = repo_root / "canonical/principles/memory"
    missing = [n for n in names if not (memory_dir / f"{n}.md").exists()]
    if missing:
        raise ValueError(f"content.principles.tier1 names modules that do not exist: {missing}")
    return names


def resolve_device_values(values: dict, environ=None) -> dict:
    """`name -> (value, source)` for the two device values content may reference (D10).

    Precedence per name: the process environment, then `vars.yaml` + `state/vars.local.yaml`.
    Env first is what makes `harness build` inside a session that already carries the device's
    real values (the claude settings `env` block, or a shell profile) bake the truth instead of
    a hand-copied local file — the file was the only source until 2026-11-04. Empty values never
    win, so an unset-but-exported variable cannot blank a slot. `source` is for display/gating.
    """
    import os

    env = os.environ if environ is None else environ
    paths = values.get("paths") or {}
    out = {}
    for name, (key, aliases) in DEVICE_ENV.items():
        for alias in aliases:
            raw = str(env.get(alias) or "").strip()
            if raw:
                out[name] = (raw.replace("\\", "/"), f"env:{alias}")
                break
        else:
            raw = str(paths.get(key) or "").strip()
            if raw:
                out[name] = (raw.replace("\\", "/"), "vars.yaml(+local)")
    return out


def env_map_from_vars(values: dict, environ=None) -> dict:
    """Device values baked into the build (D10) — the `{{env:...}}` substitution map."""
    return {name: value for name, (value, _source) in resolve_device_values(values, environ).items()}


def command_rel(adapter: dict, rel: str) -> str:
    """Where `commands/<rel>` lands for this adapter (D8).

    `projection: skill` turns a prompt template into a flat DSH skill bundle instead of a
    command file: the file stem is the skill name and the namespace prefix disappears.
    """
    commands = adapter.get("commands") or {}
    if str(commands.get("projection") or "dir") == "skill":
        return f"skills/{Path(rel).stem}/SKILL.md"
    parts = rel.split("/")
    path_style = str(commands.get("path_style") or "nested")
    if path_style == "flat" and len(parts) > 1:
        parts = ["-".join(parts)]
    return "commands/" + "/".join(parts)


def role_skill_name(adapter: dict, stem: str) -> str:
    """Agent card → skill identity under `agents.projection: role-skill`."""
    agents = adapter.get("agents") or {}
    return f"{str(agents.get('name_prefix') or '')}{stem}"


def _emit(tree: dict, key: str, text: str, origin: str) -> None:
    """Two sources must not write one artifact path (a projection can collide with a skill)."""
    if key in tree:
        raise ValueError(f"{key} produced twice — {origin} collides with another artifact")
    tree[key] = text


def ref_map_for(repo_root: Path, adapter: dict, commands_dir: Path) -> dict:
    """canonical source path → deployed rel path, for one adapter.

    The single place that answers "what may a `{{ref:...}}` point at": only targets this
    adapter actually produces. Content is agent-agnostic, so the map (not the content)
    carries the per-agent projection.
    """
    entries = _entries(adapter)
    ref_map = {"commands/" + p.relative_to(commands_dir).as_posix():
               command_rel(adapter, p.relative_to(commands_dir).as_posix())
               for p in sorted(commands_dir.rglob("*.md"))}
    if "memory" in entries:
        for p in sorted((repo_root / "canonical/principles/memory").glob("*.md")):
            ref_map[f"principles/memory/{p.name}"] = f"memory/{p.name}"
    entry_name = Path(str((adapter.get("entry") or {}).get("dest") or "")).name
    if entry_name:
        # the composite source is deployed as the entry artifact, never as principles/entry.md
        ref_map["principles/entry.md"] = entry_name
    for name in adapter.get("skills") or []:
        for p in sorted((repo_root / "canonical/skills" / str(name)).rglob("*")):
            if p.is_file():
                rel = p.relative_to(repo_root / "canonical/skills").as_posix()
                ref_map[f"skills/{rel}"] = f"skills/{rel}"
    for name in adapter.get("support") or []:
        for p in sorted((repo_root / "canonical" / str(name)).rglob("*")):
            if p.is_file():
                rel = p.relative_to(repo_root / "canonical").as_posix()
                ref_map[rel] = rel
        ref_map[str(name)] = str(name)
    for name in adapter.get("scripts") or []:
        ref_map[f"scripts/{name}"] = f"scripts/{name}"
    agents_spec = adapter.get("agents") or {}
    if str(agents_spec.get("projection") or "file") == "role-skill":
        for p in sorted((repo_root / "canonical" / "agents").glob("*.md")):
            ref_map[f"agents/{p.name}"] = f"skills/{role_skill_name(adapter, p.stem)}/SKILL.md"
    return ref_map


def _context(repo_root: Path, agent: str, adapter: dict, commands_dir: Path, entry_path: Path,
             env_map: dict = None, tier1: list = None):
    entries = _entries(adapter)
    home = str(adapter.get("home_dir") or "")
    ref_map = ref_map_for(repo_root, adapter, commands_dir)

    def cmd_rel(rel: str) -> str:
        return command_rel(adapter, rel)

    entry_spec = adapter.get("entry") or {}
    inline = entry_spec.get("renderer") == "flat-agents-md"
    modules, inline_titles = [], {}
    names = list(tier1 or [])
    if entry_path.exists() and names:
        modules = [parse_document((repo_root / "canonical/principles/memory" / f"{n}.md").read_text(encoding="utf-8"), path=n)
                   for n in names]
        if inline:
            inline_titles = {f"principles/memory/{n}.md": (d.sections[0].title if d.sections else n)
                             for n, d in zip(names, modules)}

    sections = (SectionMode(kind="inline") if inline
                else SectionMode(kind="import", template="@./memory/{name}.md") if entry_spec.get("renderer") == "thin-claude-md"
                else SectionMode(kind="none"))
    shell = shell_from_adapter(agent, adapter, sections, home=home, ref_map=ref_map,
                               inline_titles=inline_titles, env_map=env_map or {})
    return shell, modules, (entry_spec, cmd_rel, entries)


def build_tree(
    repo_root: Path,
    adapters: dict,
    agents: Optional[Iterable[str]] = None,
) -> dict:
    """Return {repo-relative build path: text} for one or more agents. No writes."""
    repo_root = Path(repo_root)
    values = load_vars(repo_root)
    env_map = env_map_from_vars(values)
    tier1 = load_tier1(repo_root)
    # Command references are agent-independent, so the static checks run once, before any
    # agent is rendered: each failure kind would otherwise ship on every agent.
    problems = (unknown_command_refs(repo_root) + misplaced_commands(repo_root)
                + user_only_imperatives(repo_root))
    if problems:
        raise ShellError("canonical instruction text fails the static checks:\n  "
                         + "\n  ".join(problems))
    names = list(agents or sorted(adapters))

    def resolve(raw: str) -> str:
        def repl(match):
            try:
                return str(_lookup(values, match.group(1)))
            except KeyError as exc:
                raise KeyError(f"unresolved ${{vars.{exc.args[0]}}} in adapter overlay") from exc

        return VAR_REF.sub(repl, str(raw))

    tree: dict = {}
    commands_dir = repo_root / "canonical" / "commands"
    agents_dir = repo_root / "canonical" / "agents"
    entry_path = repo_root / "canonical" / "principles" / "entry.md"

    for agent in names:
        adapter = adapters[agent]
        root = f"build/{agent}"
        shell, modules, (entry_spec, cmd_rel, entries) = _context(
            repo_root, agent, adapter, commands_dir, entry_path, env_map, tier1)

        # --- rendered: commands -------------------------------------------------
        command_projection = str((adapter.get("commands") or {}).get("projection") or "dir")
        for src in sorted(commands_dir.rglob("*.md")):
            doc = parse_document(src.read_text(encoding="utf-8"), path=str(src))
            rel = cmd_rel(src.relative_to(commands_dir).as_posix())
            if command_projection == "skill":
                _emit(tree, f"{root}/{rel}",
                      shell.render_named_skill(doc, src.stem),
                      f"command {src.name} projected as a skill")
            else:
                _emit(tree, f"{root}/{rel}", shell.render_document(doc), f"command {src.name}")

        # --- rendered: agents (+ per-agent overlay; codex TOML / dsh role skill) ----
        agents_spec = adapter.get("agents") or {}
        agents_format = str(adapter.get("agents_format") or "md")
        if agents_format not in ("md", "toml"):
            raise ValueError(f"adapter {agent!r}: unknown agents_format {agents_format!r} "
                             "(expected md or toml)")
        if str(agents_spec.get("projection") or "file") == "role-skill":
            for src in sorted(agents_dir.glob("*.md")):
                doc = parse_document(src.read_text(encoding="utf-8"), path=str(src))
                name = role_skill_name(adapter, src.stem)
                _emit(tree, f"{root}/skills/{name}/SKILL.md",
                      shell.render_named_skill(doc, name, agent=True),
                      f"agent {src.name} projected as a role skill")
        else:
            for src in sorted(agents_dir.glob("*.md")):
                doc = parse_document(src.read_text(encoding="utf-8"), path=str(src))
                if agents_format == "toml":
                    _emit(tree, f"{root}/agents/{src.stem}.toml", shell.render_agent_toml(doc),
                          f"agent {src.name} rendered as TOML")
                    continue
                overlay_path = repo_root / "adapters" / agent / "overlays" / "agents" / f"{src.stem}.yaml"
                overlay = {}
                if overlay_path.exists():
                    import yaml

                    overlay = yaml.safe_load(overlay_path.read_text(encoding="utf-8")) or {}
                _emit(tree, f"{root}/agents/{src.name}", shell.render_agent(doc, overlay, resolve),
                      f"agent {src.name}")

        # --- rendered: entry composite -----------------------------------------
        entry_name = Path(str(entry_spec.get("dest") or "")).name
        if entry_name and entry_path.exists():
            _emit(tree, f"{root}/{entry_name}",
                  shell.render_composite(
                      parse_document(entry_path.read_text(encoding="utf-8"), path=str(entry_path)),
                      modules),
                  "entry composite")

        # --- md assets: slots projected, frontmatter untouched ------------------
        def add_md_asset(src: Path, rel: str) -> None:
            doc = parse_document(src.read_text(encoding="utf-8"), path=str(src))
            _emit(tree, rel, shell.render_verbatim_text(doc), src.name)

        if "memory" in entries:
            for p in sorted((repo_root / "canonical/principles/memory").glob("*.md")):
                add_md_asset(p, f"{root}/memory/{p.name}")

        for name in adapter.get("skills") or []:
            base = repo_root / "canonical/skills" / str(name)
            for p in sorted(base.rglob("*")):
                if not p.is_file():
                    continue
                rel = f"{root}/skills/{name}/{p.relative_to(base).as_posix()}"
                if p.suffix == ".md":
                    add_md_asset(p, rel)
                else:
                    _emit(tree, rel, shell.render_text(p.read_text(encoding="utf-8")), p.name)

        for name in adapter.get("support") or []:
            base = repo_root / "canonical" / str(name)
            for p in sorted(base.rglob("*")):
                if p.is_file():
                    rel = f"{root}/{name}/{p.relative_to(base).as_posix()}"
                    if p.suffix == ".md":
                        add_md_asset(p, rel)
                    else:
                        _emit(tree, rel, shell.render_text(p.read_text(encoding="utf-8")), p.name)

        for name in adapter.get("scripts") or []:
            src = repo_root / "canonical/scripts" / str(name)
            _emit(tree, f"{root}/scripts/{name}", shell.render_text(src.read_text(encoding="utf-8")),
                  f"script {name}")

        # --- verbatim: plugins (templates live beside the adapter) --------------
        for plugin in adapter.get("plugins") or []:
            template = str(plugin.get("template") or "")
            if template:
                src = repo_root / "adapters" / agent / template
                rel = f"{root}/plugins/{Path(template).name.removesuffix('.template')}"
                _emit(tree, rel, shell.render_text(src.read_text(encoding="utf-8")),
                      f"plugin template {template}")

    return tree


def _entries(adapter: dict) -> set:
    out = set()
    for target in adapter.get("targets") or []:
        out.update(str(name) for name in (target.get("entries") or []))
    return out
