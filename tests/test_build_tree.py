"""N1 契约测试 — `harness.renderer.build_tree`（完整 build 树，一 rel 路径两根）。

B1 树完整：claude 必须含 CLAUDE.md / commands / agents / memory / skills(5) / scripts；
   opencode 必须含 AGENTS.md / commands / agents / skills(5)，且**不含** memory。
B2 渲染类产物与既有基线一致：commands 32 个与 `build/` 相同；agents 8 个相同（模折叠）；CLAUDE.md == state/rendered 基线；AGENTS.md 由 inline 组合。
B3 逐字节拷贝类产物与源相同：memory（17）、skills（全部文件）、scripts、plugins。
B4 槽位替换：非 md 文本（sh/py/yaml）同样解析 `{{env:}}` / `{{ref:}}`，不留原始槽。
B5 纯函数：同输入两次结果相同，且不写仓库。
B6 目标映射：build/<agent>/<rel> → home_dir/<rel>，且只覆盖 entries 白名单内的路径。
B7 引用必须可解析：`{{ref:}}` 指向本 adapter 不产出的目标 → 构建失败（spec：引用目标必须存在）。
B8 退役内容归 archive/：`canonical/` 里不允许出现 `_retired/`（否则会随技能一起部署）。
"""

import hashlib
import re
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.cli import build_targets  # noqa: E402
from harness.renderer import build_tree  # noqa: E402


def adapters():
    return {
        a: yaml.safe_load((REPO / f"adapters/{a}/adapter.yaml").read_text(encoding="utf-8"))
        for a in ("claude", "opencode", "codex", "dsh")
    }


def unfold(text: str) -> str:
    out, buf = [], None
    for line in text.splitlines():
        if buf is not None and line.startswith("  ") and not line.strip().startswith("-"):
            buf += " " + line.strip()
            continue
        if buf is not None:
            out.append(buf)
            buf = None
        if line.startswith("description: "):
            buf = line
        else:
            out.append(line)
    if buf is not None:
        out.append(buf)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


@pytest.fixture(scope="module")
def tree():
    return build_tree(REPO, adapters())


def test_b1_tree_is_complete(tree):
    claude = sorted(p for p in tree if p.startswith("build/claude/"))
    opencode = sorted(p for p in tree if p.startswith("build/opencode/"))
    codex = sorted(p for p in tree if p.startswith("build/codex/"))

    def under(prefix, paths):
        return [x for x in paths if x.startswith(prefix)]

    assert "build/claude/CLAUDE.md" in tree
    assert "build/opencode/AGENTS.md" in tree
    assert "build/codex/AGENTS.md" in tree
    assert len(under("build/claude/commands/", claude)) == 14
    assert len(under("build/claude/agents/", claude)) == 4
    assert len(under("build/claude/memory/", claude)) == 17
    assert len(under("build/claude/scripts/", claude)) == 5
    sk = under("build/claude/skills/", claude)
    assert len({x.split("/")[3] for x in sk}) == 5
    assert len(under("build/opencode/memory/", opencode)) == 17, "memory 现在也部署给 opencode（按需加载）"
    osk = under("build/opencode/skills/", opencode)
    assert {x.split("/")[3] for x in osk} == {
        "investigation-protocol", "log", "subagent-delegation", "todo", "workflow-discipline"}
    assert len(under("build/opencode/scripts/", opencode)) == 3
    assert len(under("build/codex/commands/", codex)) == 14
    assert len(under("build/codex/agents/", codex)) == 4
    assert len(under("build/codex/memory/", codex)) == 17
    csk = under("build/codex/skills/", codex)
    assert {x.split("/")[3] for x in csk} == {
        "investigation-protocol", "log", "subagent-delegation", "todo", "workflow-discipline"}
    assert len(under("build/codex/scripts/", codex)) == 3


def test_b2_rendered_outputs_match_the_baseline(tree):
    for agent in ("claude", "opencode", "codex"):
        style = adapters()[agent]["commands"].get("path_style")
        for src in sorted((REPO / "canonical/commands").rglob("*.md")):
            parts = list(src.relative_to(REPO / "canonical/commands").parts)
            if style == "flat" and len(parts) > 1:
                parts = ["-".join(parts)]
            rel = f"build/{agent}/commands/" + "/".join(parts)
            ref = REPO / rel
            assert rel in tree
            if ref.exists():
                assert tree[rel] == ref.read_text(encoding="utf-8"), rel
        for src in sorted((REPO / "canonical/agents").glob("*.md")):
            ext = adapters()[agent].get("agents_format") or "md"
            name = f"{src.stem}.{ext}" if ext == "toml" else src.name
            rel = f"build/{agent}/agents/{name}"
            ref = (REPO / rel).read_text(encoding="utf-8")
            assert tree[rel] == unfold(ref), rel
    entry = REPO / "build/claude/CLAUDE.md"
    assert tree["build/claude/CLAUDE.md"] == entry.read_text(encoding="utf-8")


def test_b3_md_assets_are_rendered_not_copied(tree):
    """memory/skills/support 的 md 现在是渲染类（ref 槽投影），非 md 仍是逐字节拷贝。"""
    for rel, text in tree.items():
        assert not re.search(r"\{\{ref:[A-Za-z0-9]", text), f"{rel}: unrendered ref slot"
        assert "{{env:" not in text, f"{rel}: unrendered env slot"
    claude_mem = tree["build/claude/memory/error-handling.md"]
    assert "~/.claude/memory/" in claude_mem
    opencode_mem = tree["build/opencode/memory/error-handling.md"]
    assert "~/.config/opencode/memory/" in opencode_mem
    # 内联进 AGENTS.md 的内容按章节引用（英文文档用英文措辞）
    assert 'the "Collaboration and Advice" section' in tree["build/opencode/AGENTS.md"]
    sh = tree["build/claude/scripts/auto-session-log.sh"]
    assert "{{env:" not in sh
    assert 'WORKSPACE="${WORKSPACE:-' in sh, "the device path must be baked into the script default"


def test_b4_non_md_text_gets_slot_substitution(tmp_path):
    """sh/py/yaml/json/mjs are plain text artifacts: env + ref slots are baked there too."""
    repo = tmp_path / "repo"
    for sub in ("canonical/commands", "canonical/agents", "canonical/principles/memory",
                "canonical/scripts", "canonical/skills/demo", "canonical/templates",
                "adapters/opencode"):
        (repo / sub).mkdir(parents=True)
    (repo / "canonical/principles/entry.md").write_text("# E\n\n**Tier 2**\n", encoding="utf-8")
    (repo / "manifest.yaml").write_text(
        "content:\n  principles:\n    tier1: [m]\n", encoding="utf-8")
    (repo / "canonical/principles/memory/m.md").write_text("m\n", encoding="utf-8")
    (repo / "canonical/skills/demo/SKILL.md").write_text("---\nname: demo\n---\nbody\n", encoding="utf-8")
    (repo / "canonical/scripts/x.sh").write_text('W="{{env:WORKSPACE}}"\n', encoding="utf-8")
    (repo / "canonical/templates/t.md").write_text("see {{ref:templates/t.md}}\n", encoding="utf-8")
    (repo / "vars.yaml").write_text('paths:\n  workspace: C:/ws\n  work_area_default: personal\n', encoding="utf-8")
    adapter = {"home_dir": "~/.x", "skills": ["demo"], "scripts": ["x.sh"], "support": ["templates"],
               "entry": {"renderer": "flat-agents-md", "dest": "~/.x/AGENTS.md"},
               "targets": [], "commands": {"syntax": "/{id}", "ref_sep": "-"}}
    tree = build_tree(repo, {"opencode": adapter})
    assert tree["build/opencode/scripts/x.sh"] == 'W="C:/ws"\n'
    assert "{{env:" not in tree["build/opencode/scripts/x.sh"]


def test_b5_build_is_pure(tree):
    assert build_tree(REPO, adapters()) == tree
    assert not (REPO / "build" / "AGENTS.md.tmp").exists()


def test_b6_targets_map_build_tree_onto_home(tree, tmp_path):
    repo = tmp_path / "repo"
    for rel, text in tree.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    home = tmp_path / "home"
    live = home / ".claude"          # home_dir = ~/.claude

    out = build_targets("claude", adapters()["claude"], repo, home=home)
    rels = {Path(t.dest).relative_to(live).as_posix() for t in out}
    assert "CLAUDE.md" in rels
    assert "memory/identity.md" in rels
    assert "skills/log/SKILL.md" in rels
    assert all(t.mode == "copy" for t in out), "D7：全部复制，没有链接"
    assert not any(r.startswith("projects") for r in rels), "白名单外路径不得成为目标"

    oc = build_targets("opencode", adapters()["opencode"], repo, home=home)
    ocrels = {Path(t.dest).relative_to(home / ".config/opencode").as_posix() for t in oc}
    assert "AGENTS.md" in ocrels
    assert "memory/identity.md" in ocrels, "opencode 也部署 memory（按需加载）"


def _tiny_repo(tmp_path, template_text: str):
    repo = tmp_path / "repo"
    for sub in ("canonical/commands", "canonical/agents", "canonical/principles/memory",
                "canonical/scripts", "canonical/templates"):
        (repo / sub).mkdir(parents=True)
    (repo / "canonical/principles/entry.md").write_text("# E\n\n**Tier 2**\n", encoding="utf-8")
    (repo / "manifest.yaml").write_text(
        "content:\n  principles:\n    tier1: [m]\n", encoding="utf-8")
    (repo / "canonical/principles/memory/m.md").write_text("m\n", encoding="utf-8")
    (repo / "canonical/scripts/x.sh").write_text("# x\n", encoding="utf-8")
    (repo / "canonical/templates/t.md").write_text(template_text, encoding="utf-8")
    (repo / "vars.yaml").write_text(
        "paths:\n  workspace: C:/ws\n  work_area_default: personal\n", encoding="utf-8")
    adapter = {"home_dir": "~/.x", "scripts": ["x.sh"], "support": ["templates"],
               "entry": {"renderer": "flat-agents-md", "dest": "~/.x/AGENTS.md"},
               "targets": [], "commands": {"syntax": "/{id}"}}
    return repo, {"opencode": adapter}


def test_b7_ref_to_an_undeployed_target_fails_the_build(tmp_path):
    """A ref is resolvable only when this adapter produces the target (spec: targets must exist)."""
    from harness.shell import ShellError

    repo, adapters_ = _tiny_repo(tmp_path, "see {{ref:scripts/missing.sh}}\n")
    with pytest.raises(ShellError) as exc:
        build_tree(repo, adapters_)
    assert "not produced by this build" in str(exc.value)


def test_b8_retired_content_lives_in_archive_not_in_canonical():
    leftover = [p.as_posix() for p in (REPO / "canonical").rglob("_retired")]
    assert not leftover, f"退役内容属于 archive/（DESIGN），留在 canonical 会被部署：{leftover}"


def test_b9_home_slot_projects_each_agents_own_root(tree):
    """同一个源写 `{{home}}`：claude 得 ~/.claude，opencode 得 ~/.config/opencode，互不串味。"""
    oc = tree["build/opencode/commands/user-check-context.md"]
    cl = tree["build/claude/commands/user/check-context.md"]
    assert "{{home}}" not in oc and "{{home}}" not in cl
    assert "~/.config/opencode" in oc
    assert "~/.claude" in cl
    assert "~/.claude" not in oc, "claude 的根不得出现在 opencode 产物里"


def _tier1_repo(tmp_path, tier1, entry_text="# E\n"):
    repo = tmp_path / "repo"
    for sub in ("canonical/commands", "canonical/agents", "canonical/principles/memory",
                "canonical/scripts"):
        (repo / sub).mkdir(parents=True)
    (repo / "canonical/principles/entry.md").write_text(entry_text, encoding="utf-8")
    for name in ("alpha", "beta"):
        (repo / "canonical/principles/memory" / f"{name}.md").write_text(
            f"# {name.title()}\n\n{name} body\n", encoding="utf-8")
    spec = "" if tier1 is None else "    tier1: [" + ", ".join(tier1) + "]\n"
    (repo / "manifest.yaml").write_text(
        "content:\n  principles:\n    entry: canonical/principles/entry.md\n" + spec,
        encoding="utf-8")
    (repo / "vars.yaml").write_text(
        "paths:\n  workspace: C:/ws\n  work_area_default: personal\n", encoding="utf-8")
    adapter = {"home_dir": "~/.x", "entry": {"renderer": "flat-agents-md", "dest": "~/.x/AGENTS.md"},
               "targets": [], "commands": {"syntax": "/{id}"}}
    return repo, {"opencode": adapter}


def test_b10_tier1_order_comes_from_the_manifest_not_the_entry(tmp_path):
    """entry 里不再有清单；顺序由 manifest 决定（entry 正文里甚至可以不提模块）。"""
    repo, adapters_ = _tier1_repo(tmp_path, ["beta", "alpha"])
    tree = build_tree(repo, adapters_)
    prompt = tree["build/opencode/AGENTS.md"]
    assert prompt.index("# Beta") < prompt.index("# Alpha"), prompt
    assert "1. `alpha`" not in prompt, "entry 不再渲染 Tier-1 清单"


def test_b11_a_manifest_without_tier1_is_an_error(tmp_path):
    from harness.renderer import load_tier1

    repo, _ = _tier1_repo(tmp_path, None)
    with pytest.raises(ValueError) as exc:
        load_tier1(repo)
    assert "content.principles.tier1" in str(exc.value)


def test_b12_tier1_naming_a_missing_module_is_an_error(tmp_path):
    from harness.renderer import load_tier1

    repo, _ = _tier1_repo(tmp_path, ["alpha", "gamma"])
    with pytest.raises(ValueError) as exc:
        load_tier1(repo)
    assert "gamma" in str(exc.value)


def test_b13_the_device_environment_wins_over_the_local_file(tmp_path, monkeypatch):
    """一台机器上跑 build 就该烘这台机器的值，而不是手抄的 vars.local.yaml。

    `vars.local.yaml` 是设备私有文件，抄错/抄自另一台机器时没有任何提示（2026-11-04 就是
    这样把一台机器的 `personal` 烘进了另一台的 AGENTS.md）。环境里有真值时以它为准。
    """
    repo, adapters_ = _tiny_repo(tmp_path, "")
    (repo / "canonical/scripts/x.sh").write_text('A="{{env:WORK_AREA_DEFAULT}}"\n', encoding="utf-8")

    assert build_tree(repo, adapters_)["build/opencode/scripts/x.sh"] == 'A="personal"\n'
    monkeypatch.setenv("WORK_AREA_DEFAULT", "work/acme")
    assert build_tree(repo, adapters_)["build/opencode/scripts/x.sh"] == 'A="work/acme"\n'


def test_b14_the_legacy_work_area_name_and_a_blank_value(tmp_path, monkeypatch):
    """`WORK_AREA`（claude settings 用的名字）同样被接受；空值不得覆盖文件里的值。"""
    repo, adapters_ = _tiny_repo(tmp_path, "")
    (repo / "canonical/scripts/x.sh").write_text('A="{{env:WORK_AREA_DEFAULT}}"\n', encoding="utf-8")

    monkeypatch.setenv("WORK_AREA", "work/globex")
    assert build_tree(repo, adapters_)["build/opencode/scripts/x.sh"] == 'A="work/globex"\n'

    monkeypatch.setenv("WORK_AREA_DEFAULT", "   ")
    assert build_tree(repo, adapters_)["build/opencode/scripts/x.sh"] == 'A="work/globex"\n'
    monkeypatch.delenv("WORK_AREA")
    assert build_tree(repo, adapters_)["build/opencode/scripts/x.sh"] == 'A="personal"\n'


def test_b15_a_backslash_workspace_is_normalized_when_it_comes_from_env(tmp_path, monkeypatch):
    repo, adapters_ = _tiny_repo(tmp_path, "")
    (repo / "canonical/scripts/x.sh").write_text('W="{{env:WORKSPACE}}"\n', encoding="utf-8")
    monkeypatch.setenv("WORKSPACE", "C:\\Users\\dev\\github\\workspace")
    assert build_tree(repo, adapters_)["build/opencode/scripts/x.sh"] == 'W="C:/Users/dev/github/workspace"\n'


def test_b16_the_canonical_name_beats_the_alias():
    """`WORK_AREA_DEFAULT` 与 `WORK_AREA` 同时存在时取前者（别名只为旧 live settings 服务）。"""
    from harness.renderer import resolve_device_values

    values = {"paths": {"workspace": "C:/ws", "work_area_default": "from-file"}}
    both = resolve_device_values(values, environ={"WORK_AREA": "old", "WORK_AREA_DEFAULT": "new"})
    assert both["WORK_AREA_DEFAULT"] == ("new", "env:WORK_AREA_DEFAULT")
    alias = resolve_device_values(values, environ={"WORK_AREA": "old"})
    assert alias["WORK_AREA_DEFAULT"] == ("old", "env:WORK_AREA")
    file_only = resolve_device_values(values, environ={})
    assert file_only["WORK_AREA_DEFAULT"] == ("from-file", "vars.yaml(+local)")



def test_b8_every_emitted_top_level_is_deployable(tree):
    """A path rendered outside `targets[].entries` never reaches live.

    `build_targets` deploys top-level entries only, so a new `support:`/`plugins:` root without
    a matching entry entry renders `{{ref:}}`-visible files that deploy silently skips. Keep the
    two sets identical per adapter.
    """
    for agent, adapter in adapters().items():
        entries = {str(e) for target in adapter.get("targets") or []
                   for e in target.get("entries") or []}
        emitted = {p.split("/")[2] for p in tree if p.startswith(f"build/{agent}/")}
        assert emitted <= entries, f"{agent}: rendered but not deployed: {sorted(emitted - entries)}"


def test_b17_codex_agents_render_as_toml(tree):
    """agents_format: toml — Codex custom agents are TOML (name/description/
    developer_instructions per developers.openai.com/codex/subagents); the md artifacts and
    their overlays are not emitted for codex, and the body keeps its codex variant."""
    import tomllib

    keys = sorted(k for k in tree if k.startswith("build/codex/agents/"))
    assert [k.rsplit("/", 1)[-1] for k in keys] == [
        "architect.toml", "engineer.toml", "pm.toml", "researcher.toml"]
    for key in keys:
        data = tomllib.loads(tree[key])
        assert data["name"] and data["description"]
        assert data["developer_instructions"].strip()
    researcher = tomllib.loads(tree["build/codex/agents/researcher.toml"])
    assert researcher["name"] == "researcher"
    assert "built-in web-search tool" in researcher["developer_instructions"]
    assert "`Agent` tool" not in researcher["developer_instructions"]


def test_b18_toml_literal_string_guard(tmp_path):
    """A body containing ''' cannot be encoded as a TOML literal string — fail the render,
    do not emit a file that silently truncates the instructions."""
    from harness.document import parse_document
    from harness.shell import ShellError, shell_from_adapter

    doc = parse_document(
        "---\nname: x\ndescription: y\n---\n\nbody with ''' inside\n", path="x.md")
    shell = shell_from_adapter("codex", {})
    with pytest.raises(ShellError, match="literal string"):
        shell.render_agent_toml(doc)
