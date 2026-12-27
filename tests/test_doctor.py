"""D1 契约测试 — `harness.doctor.check_artifact_refs` / `check_device_area_registered`。

产物里的 home 路径必须落在**本 agent 自己的** build 树里：
- 出现另一个 agent 的根（`~/.claude/` 在 opencode 产物里）→ 投影没发生，线上路径不存在；
- 引用本 agent 未部署的 `<home>/scripts/<name>` → 命令会在执行时才失败。

烘进产物的 `WORK_AREA_DEFAULT` 必须是 workspace 注册表（`areas.toml`）里真实存在的区域：
拼错、或抄了另一台机器的值，都会"渲染成功"并让新建产物静默落到错误目录。

两者都是"渲染成功、运行时才炸"，因此需要门禁而不是靠人工扫 live。
"""

import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.doctor import (  # noqa: E402
    check_artifact_refs,
    check_device_area_registered,
    check_skill_references,
)


def _repo(tmp_path, command_text: str, scripts=("deploy.sh",)):
    repo = tmp_path / "repo"
    for sub in ("canonical/commands/user", "canonical/agents", "canonical/principles/memory",
                "canonical/scripts"):
        (repo / sub).mkdir(parents=True)
    (repo / "canonical/principles/entry.md").write_text(
        "# E\n\n**Tier 2**\n", encoding="utf-8")
    (repo / "manifest.yaml").write_text(
        "content:\n  principles:\n    tier1: [m]\n", encoding="utf-8")
    (repo / "canonical/principles/memory/m.md").write_text("m\n", encoding="utf-8")
    (repo / "canonical/commands/user/demo.md").write_text(command_text, encoding="utf-8")
    for name in scripts:
        (repo / "canonical/scripts" / name).write_text("# x\n", encoding="utf-8")
    (repo / "vars.yaml").write_text(
        "paths:\n  workspace: C:/ws\n  work_area_default: personal\n", encoding="utf-8")

    adapters = {}
    for agent, home in (("claude", "~/.claude"), ("opencode", "~/.config/opencode")):
        adapters[agent] = {"home_dir": home, "scripts": list(scripts),
                           "entry": {"renderer": "flat-agents-md", "dest": f"{home}/ENTRY.md"},
                           "targets": [], "commands": {"syntax": "/{id}"}}
    return repo, adapters


def test_clean_tree_passes(tmp_path):
    repo, adapters = _repo(tmp_path, "no absolute paths here\n")
    check = check_artifact_refs(repo, adapters)
    assert check.ok, check.detail


def test_another_agents_root_is_reported(tmp_path):
    repo, adapters = _repo(tmp_path, "cache: ~/.claude/cache/demo.diff\n")
    check = check_artifact_refs(repo, adapters)
    assert not check.ok
    assert "build/opencode/commands/user/demo.md" in check.detail
    assert "the claude root" in check.detail


def test_an_undeployed_script_is_reported(tmp_path):
    repo, adapters = _repo(tmp_path, 'python ~/.claude/scripts/absent.py\n')
    check = check_artifact_refs(repo, {"claude": adapters["claude"]})
    assert not check.ok
    assert "absent.py is not deployed by claude" in check.detail


def test_a_deployed_script_passes(tmp_path):
    repo, adapters = _repo(tmp_path, 'python ~/.claude/scripts/deploy.sh\n')
    check = check_artifact_refs(repo, {"claude": adapters["claude"]})
    assert check.ok, check.detail


def test_a_hardcoded_own_home_is_still_wrong_for_the_other_agent(tmp_path):
    """Shared content cannot name either root: what is correct for claude dangles on opencode.

    This is why such paths need a projection slot instead of a literal — the check reports the
    literal wherever the agent is not the owner.
    """
    repo, adapters = _repo(tmp_path, 'python ~/.claude/scripts/deploy.sh\n')
    check = check_artifact_refs(repo, adapters)
    assert not check.ok
    assert "build/claude/commands/user/demo.md" not in check.detail
    assert "build/opencode/commands/user/demo.md" in check.detail


def _skills_repo(tmp_path, entry_text: str, skills=("log", "subagent-delegation")):
    """Render-face minimal repo: entry + memory dir, plus declared skill directories."""
    repo = tmp_path / "repo"
    for sub in ("canonical/principles/memory", "canonical/commands/user",
                "canonical/agents", *(f"canonical/skills/{name}" for name in skills)):
        (repo / sub).mkdir(parents=True)
    (repo / "canonical/principles/entry.md").write_text(entry_text, encoding="utf-8")
    (repo / "canonical/principles/memory/m.md").write_text("m\n", encoding="utf-8")
    # the collision case must exist in the test world: a stem-whitelist regression would
    # whitelist this file's stem and silently pass the stale-name test below
    (repo / "canonical/principles/memory/subagents.md").write_text("m\n", encoding="utf-8")
    (repo / "manifest.yaml").write_text(
        "content:\n"
        "  principles:\n"
        "    entry: canonical/principles/entry.md\n"
        "    memory_dir: canonical/principles/memory/\n"
        "  skills_dir: canonical/skills/\n"
        "  commands_dir: canonical/commands/\n"
        "  agents_dir: canonical/agents/\n", encoding="utf-8")
    return repo


def test_declared_skill_references_pass(tmp_path):
    repo = _skills_repo(tmp_path, (
        "## On-Demand Modules\n\n"
        "Load via the matching skill (`subagent-delegation`, `log`) or the pointer at the end.\n"))
    check = check_skill_references(repo, yaml.safe_load((repo / "manifest.yaml").read_text(encoding="utf-8")))
    assert check.ok, check.detail


def test_a_stale_skill_name_is_reported_with_location(tmp_path):
    """The bug class this guards: `subagents` written for the `subagent-delegation` skill —
    renders green on every agent, fails only when a session tries to load the skill."""
    repo = _skills_repo(tmp_path, (
        "## On-Demand Modules\n\n"
        "Load only when needed — via the matching skill (`subagents`, `log`), never inline.\n"))
    manifest = yaml.safe_load((repo / "manifest.yaml").read_text(encoding="utf-8"))
    check = check_skill_references(repo, manifest)
    assert not check.ok
    assert "canonical/principles/entry.md:3" in check.detail
    assert "`subagents` is not a skill" in check.detail


def test_a_token_wrapped_off_the_skill_word_line_is_still_checked(tmp_path):
    """Paragraph granularity: wrapped prose moves the token below the line saying "skill"."""
    repo = _skills_repo(tmp_path, (
        "## Yield\n\n"
        "The skills — `log` and\n"
        "`ghost-skill` — never override project rules.\n"))
    manifest = yaml.safe_load((repo / "manifest.yaml").read_text(encoding="utf-8"))
    check = check_skill_references(repo, manifest)
    assert not check.ok
    assert "`ghost-skill` is not a skill" in check.detail


def test_a_backticked_word_away_from_the_word_skill_is_ignored(tmp_path):
    repo = _skills_repo(tmp_path, (
        "## Notes\n\n"
        "Run `commit-lane` on the staged diff before any commit.\n"))
    manifest = yaml.safe_load((repo / "manifest.yaml").read_text(encoding="utf-8"))
    check = check_skill_references(repo, manifest)
    assert check.ok, check.detail


def test_projected_role_skills_are_declared_only_with_a_prefix(tmp_path):
    """`role-<agent>` names are declared by a role-skill projection, not by canonical/skills/.

    Guard against two regressions: a projectless adapter must not whitelist anything, and a
    missing `name_prefix` must not admit bare `x` (the typo class this check exists for).
    """
    repo = _skills_repo(tmp_path, (
        "## Roles\n\n"
        "Load the `role-x` skill before delegating to the x role.\n"))
    (repo / "canonical/agents/x.md").write_text("# x\n", encoding="utf-8")
    manifest = yaml.safe_load((repo / "manifest.yaml").read_text(encoding="utf-8"))
    projecting = {"dsh": {"agents": {"projection": "role-skill", "name_prefix": "role-"}}}

    assert check_skill_references(repo, manifest, projecting).ok
    assert not check_skill_references(repo, manifest).ok, "no adapter → no declared projection"
    bare = {"dsh": {"agents": {"projection": "role-skill"}}}
    assert not check_skill_references(repo, manifest, bare).ok, "a bare prefix admits typo names"

    ghost = _skills_repo(tmp_path / "ghost", (
        "## Roles\n\n"
        "Load the `role-ghost` skill before delegating.\n"))
    ghost_manifest = yaml.safe_load((ghost / "manifest.yaml").read_text(encoding="utf-8"))
    check = check_skill_references(ghost, ghost_manifest, projecting)
    assert not check.ok and "`role-ghost` is not a skill" in check.detail


def _device_repo(tmp_path, area: str | None, registry: dict | None):
    """A repo whose device values point at a fake workspace with an optional areas.toml."""
    repo = tmp_path / "repo"
    repo.mkdir()
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    paths = f"  workspace: {workspace.as_posix()}\n"
    if area is not None:
        paths += f"  work_area_default: {area}\n"
    (repo / "vars.yaml").write_text(f"paths:\n{paths}", encoding="utf-8")
    if registry is not None:
        body = "".join(f'[[area]]\nid = "{name}"\nroot = "{name}"\n\n' for name in registry)
        (workspace / "areas.toml").write_text(body, encoding="utf-8")
    return repo, workspace


def test_a_registered_area_passes(tmp_path):
    repo, _ = _device_repo(tmp_path, "work/acme", ["personal", "work/acme"])
    check = check_device_area_registered(repo)
    assert check.ok and check.checked, check.detail


def test_a_real_area_passes_even_if_it_is_the_other_machines(tmp_path):
    """Known limit: `personal` is a registered area, so the registry check cannot tell that this
    machine should say `work/acme`. It catches what is not an area at all."""
    repo, _ = _device_repo(tmp_path, "personal", ["personal", "work/acme"])
    assert check_device_area_registered(repo).ok


def test_an_unregistered_area_is_reported(tmp_path):
    repo, _ = _device_repo(tmp_path, "home", ["personal", "work/acme"])
    check = check_device_area_registered(repo)
    assert not check.ok
    assert "registered: personal, work/acme" in check.detail


def test_the_environment_wins_in_the_gate_too(tmp_path, monkeypatch):
    """A stale exported value must not pass just because the local file says something valid."""
    repo, _ = _device_repo(tmp_path, "personal", ["personal"])
    monkeypatch.setenv("WORK_AREA_DEFAULT", "work/ghost")
    check = check_device_area_registered(repo)
    assert not check.ok
    assert "env:WORK_AREA_DEFAULT" in check.detail


def test_missing_registry_is_skipped_not_failed(tmp_path):
    """areas.toml belongs to the workspace repo — a soft dependency cannot fail this repo. It
    cannot pass it either: the check did not run, so it vouches for nothing."""
    repo, _ = _device_repo(tmp_path, "personal", None)
    check = check_device_area_registered(repo)
    assert check.ok and not check.checked
    assert "soft dependency" in check.detail and "unchecked" in check.detail


def test_an_unset_area_fails(tmp_path):
    repo, _ = _device_repo(tmp_path, None, ["personal"])
    check = check_device_area_registered(repo)
    assert not check.ok
    assert "paths.work_area_default" in check.detail


def test_an_unexpected_registry_shape_fails_loudly(tmp_path):
    """读不懂注册表 ≠ "这个区域没注册"：两者必须给出不同原因，否则会误导人改错东西。"""
    repo, workspace = _device_repo(tmp_path, "personal", None)
    (workspace / "areas.toml").write_text("area = 3\n", encoding="utf-8")
    check = check_device_area_registered(repo)
    assert not check.ok
    assert "unexpected areas.toml shape" in check.detail


def _zone_repo(tmp_path, text: str):
    repo = tmp_path / "repo"
    (repo / "canonical/skills/x").mkdir(parents=True)
    (repo / "canonical/skills/x/SKILL.md").write_text(text, encoding="utf-8")
    return repo, {"content": {"skills_dir": "canonical/skills"}}


def test_command_syntax_in_a_copied_zone_is_reported_with_the_lints_boundary(tmp_path):
    """Skills and support assets are kept free of command syntax: in a non-markdown asset a
    `/user:<id>` ships unprojected on every agent. Where an id ends is defined once, in
    `harness.lint`, and read here too. Text glued to an id is not a reference by that boundary,
    so this check leaves it to the lint, which refuses it."""
    from harness.doctor import check_command_syntax_in_verbatim_zones

    text = ("run /user:commit\n"
            "see https://host/user:pass@h and input/output:mode\n"
            "the path commands/user:commit.md and the name /user:my_cmd\n"
            "misspelt: /user:ab-L\n"
            "the bare form /commit\n")
    repo, manifest = _zone_repo(tmp_path, text)
    check = check_command_syntax_in_verbatim_zones(repo, manifest, {"commit"})
    assert not check.ok
    assert [hit.split(":")[1] for hit in check.detail.split("\n")] == ["1", "4", "5"]
    repo, manifest = _zone_repo(tmp_path / "clean", "no syntax here\n")
    assert check_command_syntax_in_verbatim_zones(repo, manifest, {"commit"}).ok
    repo, manifest = _zone_repo(tmp_path / "none", text)
    assert check_command_syntax_in_verbatim_zones(repo, manifest, set()).detail == "no commands registered"
