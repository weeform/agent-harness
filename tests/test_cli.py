"""N1 契约测试 — `harness.cli`（build 树 → 目标映射 → 端到端部署闭环）。

C1 映射：build/<agent>/<rel> → <home_dir>/<rel>，全部 copy，且只覆盖 entries 白名单。
C2 settings 轴不在范围内 → 不产出目标。
C3 端到端：空设备 → 全部 deploy → apply → 再 status 全 noop。
C4 ledger 记录命中 → managed（不会退回 ask）。
C5 已知边界：只枚举 build 里的文件，live 里多出来的外来文件不在目标集内（记录在案）。
C6 build 没有产出目标 → 拒绝（2），不以 0 冒充成功。
C7 adapter 没有 home_dir → 拒绝，不去猜部署根目录。
C8 park 一个链接同样是写 live：没有 --record 就拒绝。
C9 `--park-orphans` 同样是写 live：没有 --record 就拒绝；孤儿进 park，不删除。
C10 dry-run 把会 park 的孤儿列进计划：计划才是评审面。
C11 `status --json` 只输出 JSON；被拒绝的分支走 stderr，stdout 为空。
C12 目的地路径上有链接：没有 --park-links 时 dry-run 和 apply 一样拒绝；有它时 dry-run 把要 park 的
C   链接和链接后面的 deploy 行都列出来（它不写盘，重算不了计划）。
C13 orphan 里的目录链接：park 的是链接本身，它指向的目录原样不动。
C14 目的地路径上的链接只由 --park-links park 一次，不再当 orphan park 第二次。
C15 build 为哪些链接负责：树的根、树的顶层、被构建 agent 的子树；别的 agent 的树不归它管。
C   目录名按大小写不敏感比；树的根、或点名 agent 的树里有读不了的目录就抛错，别的 agent 的不抛。
C16 链接套链接时 park 离 live 根最近的那一层：里层的不去动，复制也不穿过外层链接写进去。
C17 build 的树里有链接时 `status` 拒绝：从前它照常出计划、exit 0，那个 entry 就从报告里消失了。
C18 `_deploy` 不知道某个 agent 的 live 根时不往下走：它没法查目的地路径上的链接。
C19 build 的清理不进链接：过期文件删掉、空目录收掉，链接既不删也不进；agent 自己的目录留着。
C20 目的地路径上有链接时 `status` 在 stderr 点名、exit 1：计划里的 noop 是事实，但这台设备上有事要做。
"""

import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.cli import Row, build_targets, status_report  # noqa: E402
from harness.executor import Executor, LocalDeviceFS  # noqa: E402
from harness.ledger import Ledger  # noqa: E402
from harness.planner import Action, Target, summarise  # noqa: E402
from harness.renderer import build_tree  # noqa: E402


def adapters():
    return {
        a: yaml.safe_load((REPO / f"adapters/{a}/adapter.yaml").read_text(encoding="utf-8"))
        for a in ("claude", "opencode", "codex")
    }


@pytest.fixture()
def staged(tmp_path):
    """把 build 树落到临时 repo 里，避免测试依赖工作区的 build/。"""
    repo = tmp_path / "repo"
    for rel, text in build_tree(REPO, adapters()).items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return repo, tmp_path / "home"


def test_c1_targets_follow_the_build_tree(staged):
    repo, home = staged
    targets = build_targets("claude", adapters()["claude"], repo, home=home)
    rels = {Path(t.dest).relative_to(home / ".claude").as_posix() for t in targets}
    assert {"CLAUDE.md", "memory/identity.md", "skills/log/SKILL.md", "agents/pm.md",
            "commands/user/commit.md", "scripts/auto-session-log.sh"} <= rels
    assert all(t.mode == "copy" for t in targets)
    assert all(t.axis == "content" for t in targets)


def test_c2_settings_axis_is_out_of_scope(staged):
    repo, home = staged
    assert build_targets("opencode", adapters()["opencode"], repo, home=home, axis="settings") == []


def test_c3_end_to_end_deploy_then_noop(staged):
    repo, home = staged
    targets = build_targets("opencode", adapters()["opencode"], repo, home=home)
    ledger = Ledger.load(repo / "state" / "manifest.json")
    executor = Executor(LocalDeviceFS(), park_root=str(home / "parked"), stamp="T")

    rows = status_report(targets, ledger)
    assert summarise([r.action for r in rows]) == {"deploy": len(targets)}

    for row in rows:
        assert executor.apply(row.action).status == "applied"
        ledger.set_deploy(row.target.agent, row.target.dest, {"kind": "copy"})

    after = status_report(targets, ledger)
    assert summarise([r.action for r in after]) == {"noop": len(targets)}, [r.action.kind for r in after]


def test_c4_recorded_targets_do_not_become_ask(staged):
    repo, home = staged
    targets = build_targets("opencode", adapters()["opencode"], repo, home=home)
    ledger = Ledger.load(repo / "state" / "manifest.json")
    for t in targets:
        ledger.set_deploy(t.agent, t.dest, {"kind": "copy"})
    rows = status_report(targets, ledger)
    assert not any(r.action.kind == "ask" for r in rows)


def test_c5_foreign_files_in_live_are_outside_the_target_set(staged):
    """已知边界（记录在案）：我们只枚举 build 里的文件，live 里多出来的不会被我们管。"""
    repo, home = staged
    targets = build_targets("claude", adapters()["claude"], repo, home=home)
    stray = (home / ".claude" / "commands" / "user" / "agent-tech.md")
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_text("manual\n", encoding="utf-8")
    rows = status_report(targets, Ledger.load(repo / "state" / "manifest.json"))
    assert all("agent-tech" not in r.target.dest for r in rows)


def test_c6_an_empty_build_is_a_refusal_not_a_silent_success(staged):
    """0 个目标时返回 0 会让人以为部署成功（例如 build 没跑）。"""
    from harness.cli import _deploy

    repo, home = staged
    assert _deploy([], Ledger.load(repo / "state" / "manifest.json"), repo, apply=True,
                   record=True, live_roots={"claude": home / ".claude"}) == 2


def test_c7_an_adapter_without_home_dir_is_a_refusal(staged):
    """home_dir 为空时，dest 会退化成 CWD 下的绝对路径 —— 必须拒绝，而不是猜。"""
    repo, home = staged
    adapter = dict(adapters()["claude"])
    adapter["home_dir"] = ""
    with pytest.raises(ValueError) as exc:
        build_targets("claude", adapter, repo, home=home)
    assert "home_dir" in str(exc.value)


def _make_dir_link(target, link):
    link.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target.resolve()), str(link.resolve()))
    else:
        link.symlink_to(target, target_is_directory=True)


def _is_link(path: Path) -> bool:
    from harness.inspector import is_link

    return is_link(path)


def test_c8_parking_a_link_is_a_write_and_needs_record(tmp_path):
    """junction 上的内容与 build 一致时首轮全是 noop，但 park 链接 + rebuild 会写 live。

    闸门若只看首轮 pending，就会在 --record 缺失时放行 —— live 改了、ledger 没存。
    """
    from harness.cli import Row as _Row
    from harness.cli import _deploy

    live = tmp_path / "live"
    real = tmp_path / "canonical"
    real.mkdir(parents=True)
    (real / "x.md").write_text("new\n", encoding="utf-8")
    src = tmp_path / "build" / "x.md"
    src.parent.mkdir()
    src.write_text("new\n", encoding="utf-8")
    try:
        try:
            _make_dir_link(real, live / "skills")
        except (OSError, NotImplementedError):
            pytest.skip("this host cannot create directory links")

        dest = live / "skills" / "x.md"
        t = Target(agent="claude", kind="skills", src=str(src), dest=str(dest), mode="copy")

        def rebuild():
            return [_Row(target=t, observed=None, action=Action("deploy", t, "replanned after parking"))]

        ledger = Ledger.load(tmp_path / "state" / "m.json")
        row = _Row(target=t, observed=None, action=Action("noop", t, "same"))
        rc = _deploy([row], ledger, tmp_path, apply=True, record=False, park_links=True,
                     live_roots={"claude": live}, rebuild=rebuild)
        assert rc == 2, "park 链接同样是写 live，必须要求 --record"
        assert (live / "skills").exists(), "拒绝时不得动那个链接"

        rc = _deploy([row], ledger, tmp_path, apply=True, record=True, park_links=True,
                     live_roots={"claude": live}, rebuild=rebuild)
        assert rc == 0
        assert not _is_link(live / "skills"), "链接应被 park 掉"
        assert dest.read_text(encoding="utf-8") == "new\n"
    finally:
        _remove_link(live / "skills")
        for parked in _parked(tmp_path, "skills"):
            _remove_link(parked)


def test_c9_parking_orphans_needs_record_too(tmp_path):
    """--park-orphans 也写 live：没有 --record 就必须拒绝，否则被搬走的文件只剩 stdout 记录。"""
    from harness.cli import Row as _Row
    from harness.cli import _deploy

    live = tmp_path / "live"
    (live / "skills").mkdir(parents=True)
    src = tmp_path / "build" / "x.md"
    src.parent.mkdir()
    src.write_text("new\n", encoding="utf-8")
    (live / "skills" / "x.md").write_text("new\n", encoding="utf-8")
    orphan = live / "skills" / "stale.md"
    orphan.write_text("legacy\n", encoding="utf-8")

    t = Target(agent="claude", kind="skills", src=str(src), dest=str(live / "skills" / "x.md"), mode="copy")
    row = _Row(target=t, observed=None, action=Action("noop", t, "same"))
    ledger = Ledger.load(tmp_path / "m.json")

    assert _deploy([row], ledger, tmp_path, apply=True, record=False, park_orphans=True,
                   live_roots={"claude": live}) == 2
    assert orphan.exists(), "拒绝时不得动用 live"

    assert _deploy([row], ledger, tmp_path, apply=True, record=True, park_orphans=True,
                   live_roots={"claude": live}) == 0
    assert not orphan.exists()
    assert list((tmp_path / "state" / "parked").rglob("stale.md")), "孤儿必须进 park，不能删除"


def test_c10_a_dry_run_previews_the_orphans_it_would_park(tmp_path, capsys):
    """orphan 列表只有在 --apply 时才被算出来的话，就没有任何预览面 —— plan 才是评审对象。"""
    from harness.cli import Row as _Row
    from harness.cli import _deploy

    live = tmp_path / "live"
    (live / "skills").mkdir(parents=True)
    src = tmp_path / "build" / "claude" / "skills" / "x.md"
    src.parent.mkdir(parents=True)
    src.write_text("new\n", encoding="utf-8")
    (live / "skills" / "x.md").write_text("new\n", encoding="utf-8")
    stale = live / "skills" / "stale.md"
    stale.write_text("legacy\n", encoding="utf-8")

    t = Target(agent="claude", kind="skills", src=str(src), dest=str(live / "skills" / "x.md"), mode="copy")
    row = _Row(target=t, observed=None, action=Action("noop", t, "same"))

    rc = _deploy([row], Ledger.load(tmp_path / "m.json"), tmp_path, apply=False,
                 park_orphans=True, live_roots={"claude": live})
    out = capsys.readouterr().out
    assert rc == 0
    assert "would change: 1" in out, out
    assert str(stale) in out, out
    assert stale.exists(), "dry-run 不得动 live"


def test_c11_status_json_is_json_and_nothing_else(tmp_path, monkeypatch, capsys):
    """`status --json` 的输出要能直接交给 `json.loads`。以前 JSON 后面还跟着逐行明细和
    summary。目标映射换成字面量，所以这个测试不读任何真实的 live 目录。"""
    import json
    import shutil

    import harness.cli as cli

    repo = tmp_path / "repo"
    (repo / "state").mkdir(parents=True)
    shutil.copytree(REPO / "adapters", repo / "adapters")
    shutil.copy(REPO / "manifest.yaml", repo / "manifest.yaml")
    src = tmp_path / "build" / "x.md"
    src.parent.mkdir()
    src.write_text("x\n", encoding="utf-8")
    live = tmp_path / "live"
    targets = [
        Target(agent="opencode", kind="entry", src=str(src),
               dest=str(live / "AGENTS.md"), mode="copy"),
        Target(agent="opencode", kind="memory", src=str(src),
               dest=str(live / "memory" / "m.md"), mode="copy")]
    monkeypatch.setattr(cli, "build_targets", lambda *args, **kwargs: targets)

    assert cli.main(["--repo", str(repo), "status", "--json", "--agent", "opencode"]) == 1
    captured = capsys.readouterr()
    assert captured.err == ""
    listed = json.loads(captured.out)
    assert [(row["agent"], Path(row["dest"]).name, row["kind"]) for row in listed] == [
        ("opencode", "AGENTS.md", "deploy"), ("opencode", "m.md", "deploy")]
    assert all(row["reason"] for row in listed)

    assert cli.main(["--repo", str(repo), "status", "--agent", "opencode"]) == 1
    text = capsys.readouterr().out
    assert "summary: {'deploy': 2}" in text and '"kind"' not in text

    # a refusal is not a plan: it goes to stderr, and whoever parses stdout finds nothing else there
    assert cli.main(["--repo", str(repo), "status", "--json", "--agent", "nope"]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "unknown agent" in captured.err

    adapter_path = repo / "adapters" / "opencode" / "adapter.yaml"
    adapter = yaml.safe_load(adapter_path.read_text(encoding="utf-8"))
    adapter["home_dir"] = ""
    dumped = yaml.safe_dump(adapter, allow_unicode=True, sort_keys=False)
    adapter_path.write_text(dumped, encoding="utf-8")
    assert cli.main(["--repo", str(repo), "status", "--json", "--agent", "opencode"]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "without home_dir" in captured.err


def _remove_link(path: Path):
    import os

    if _is_link(path):
        os.unlink(path) if os.path.islink(path) else os.rmdir(path)


def _lock(monkeypatch, folder):
    """Make `folder` look like a directory this process may not read."""
    import os

    real, denied = os.scandir, os.path.normcase(str(folder))

    def scandir(path="."):
        if os.path.normcase(os.path.abspath(os.fspath(path))) == denied:
            raise PermissionError(13, "Access is denied", os.fspath(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", scandir)


def _parked(tmp_path, name):
    """Links called `name` in the park directory — read without following one, so a link that is
    parked behind another is not counted as parked itself."""
    from harness.inspector import list_tree

    return sorted(path for path in list_tree(tmp_path / "state" / "parked")[1] if path.name == name)


def _link_in_front_of_a_destination(tmp_path):
    """`live/skills` is a directory link onto a directory whose x.md already equals the build's:
    the row plans `noop`, and only `--park-links` gets the copy deployment going."""
    from harness.cli import Row

    live = tmp_path / "live"
    real = tmp_path / "canonical"
    real.mkdir(parents=True)
    (real / "x.md").write_text("new\n", encoding="utf-8")
    src = tmp_path / "build" / "x.md"
    src.parent.mkdir()
    src.write_text("new\n", encoding="utf-8")
    target = Target(agent="claude", kind="skills", src=str(src), dest=str(live / "skills" / "x.md"), mode="copy")
    _make_dir_link(real, live / "skills")  # last, so a failure above leaves no link behind
    return live, target, Row(target=target, observed=None, action=Action("noop", target, "same"))


def test_c12_a_dry_run_without_park_links_is_refused_like_an_apply(tmp_path, capsys):
    """目的地路径上有链接：没有 --park-links 时 apply 被拒绝。dry-run 用同一组参数也要拒绝（exit 2、
    同一条原因）——从前它只打一行 `! link`，接着报"零变更"、exit 0，读起来就是"没事可做"。
    带 --park-links 的 apply 先 park 链接、再重算计划；dry-run 不写盘，做不了这两步，它把两步都说出来。"""
    from harness.cli import _deploy

    live, target, row = _link_in_front_of_a_destination(tmp_path)
    ledger = Ledger.load(tmp_path / "state" / "m.json")
    try:
        for apply in (False, True):
            assert _deploy([row], ledger, tmp_path, apply=apply, record=True,
                           live_roots={"claude": live}) == 2, apply
            captured = capsys.readouterr()
            assert captured.out == "", apply
            assert ("refusing to copy through a link" in captured.err
                    and str(live / "skills") in captured.err and "--park-links" in captured.err), captured.err
        assert _is_link(live / "skills"), "a refusal moves nothing"

        assert _deploy([row], ledger, tmp_path, apply=False, park_links=True,
                       live_roots={"claude": live}) == 0
        out = capsys.readouterr().out
        lines = [line.strip() for line in out.splitlines() if line.strip()]
        assert lines[0] == f"~ {'park-link':12s} {live / 'skills'}"
        assert lines[1] == f"~ {'deploy':12s} {target.dest} — behind {live / 'skills'}, parked first"
        assert "would change: 2 | asked: 0 | total: 1" in out
        assert _is_link(live / "skills"), "a dry run parks nothing"
    finally:
        _remove_link(live / "skills")


def test_c13_parking_an_orphan_link_moves_the_link_not_what_it_points_at(tmp_path, capsys):
    """受管目录里多出来的目录链接是一个 orphan。park 它时移走的是链接本身，它指向的目录必须原样
    不动——从前的扫描会走进链接，把那里的文件当成 orphan 搬走。"""
    from harness.cli import _deploy

    live = tmp_path / "live"
    (live / "skills").mkdir(parents=True)
    src = tmp_path / "build" / "claude" / "skills" / "x.md"  # where the orphan scan looks for build files
    src.parent.mkdir(parents=True)
    src.write_text("new\n", encoding="utf-8")
    (live / "skills" / "x.md").write_text("new\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("keep\n", encoding="utf-8")
    link = live / "skills" / "legacy"
    target = Target(agent="claude", kind="skills", src=str(src), dest=str(live / "skills" / "x.md"), mode="copy")
    row = Row(target=target, observed=None, action=Action("noop", target, "same"))
    ledger = Ledger.load(tmp_path / "m.json")

    _make_dir_link(outside, link)
    try:
        assert _deploy([row], ledger, tmp_path, apply=False, park_orphans=True,
                       live_roots={"claude": live}) == 0
        out = capsys.readouterr().out
        assert out.count("~ park ") == 1 and str(link) in out
        assert "the link is moved, not what it points at" in out
        assert "would change: 1 | asked: 0" in out and _is_link(link)
    finally:
        _remove_link(link)

    _make_dir_link(outside, link)
    try:
        assert _deploy([row], ledger, tmp_path, apply=True, record=True, park_orphans=True,
                       live_roots={"claude": live}) == 0
        assert "changes: 0 | parked: 1 | asked: 0" in capsys.readouterr().out
        assert not link.exists() and not _is_link(link)
        assert sorted(path.name for path in outside.iterdir()) == ["precious.txt"]
        assert (outside / "precious.txt").read_text(encoding="utf-8") == "keep\n"
        assert len(_parked(tmp_path, "legacy")) == 1, "what was parked is the link itself"

        assert _deploy([row], ledger, tmp_path, apply=False, park_orphans=True,
                       live_roots={"claude": live}) == 0
        assert "would change: 0 | asked: 0" in capsys.readouterr().out, "nothing is left to park"
    finally:
        _remove_link(link)
        for parked in _parked(tmp_path, "legacy"):
            _remove_link(parked)


def test_c14_a_link_on_a_destinations_path_is_parked_once_not_also_as_an_orphan(tmp_path, capsys):
    """目的地路径上的链接由 --park-links 负责：park 之后计划重算，复制落地。它在 orphan 扫描里也是
    一个条目，两个 flag 同时给时不能再当 orphan park 一次——那时那个路径上已经是刚部署出来的真目录。"""
    import re

    from harness.cli import _deploy

    live, target, row = _link_in_front_of_a_destination(tmp_path)

    def rebuild():
        return [Row(target=target, observed=None, action=Action("deploy", target, "replanned after parking"))]

    ledger = Ledger.load(tmp_path / "state" / "m.json")
    try:
        assert _deploy([row], ledger, tmp_path, apply=False, park_links=True, park_orphans=True,
                       live_roots={"claude": live}) == 0
        out = capsys.readouterr().out
        assert out.count("~ park-link ") == 1 and not re.search(r"~ park\s{2,}", out), out
        assert "would change: 2 | asked: 0 | total: 1" in out

        assert _deploy([row], ledger, tmp_path, apply=True, record=True, park_links=True,
                       park_orphans=True, live_roots={"claude": live}, rebuild=rebuild) == 0
        assert "changes: 1 | parked: 1 | asked: 0 | total: 1" in capsys.readouterr().out
        assert not _is_link(live / "skills"), "the link was parked"
        assert (live / "skills" / "x.md").read_text(encoding="utf-8") == "new\n", "the copy stays in place"
        assert len(_parked(tmp_path, "skills")) == 1
    finally:
        _remove_link(live / "skills")
        for parked in _parked(tmp_path, "skills"):
            _remove_link(parked)


def test_c15_which_links_a_build_answers_for(tmp_path, monkeypatch):
    """build 为哪些链接负责：树的根、树的顶层、以及被构建 agent 的子树里的全部链接。没被构建的 agent
    的树不是这次 build 的对象——那棵树由 deploy / status 自己把关，它们只看点名的 agent，不看点名的
    agent 之外和顶层。读不了的目录直接抛错：`os.walk` 默认跳过它，里面的链接就没人看见。"""
    import os

    from harness.cli import _links_in_build_tree

    real = tmp_path / "real"
    (real / "claude" / "commands").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    links = {}
    try:
        for name in ("claude/skills", "claude/commands/deep", "codex/skills", "README.md"):
            links[name] = real / name
            _make_dir_link(outside, real / name)
        assert _links_in_build_tree(real, ["claude"]) == sorted(
            [links["README.md"], links["claude/skills"], links["claude/commands/deep"]])
        assert _links_in_build_tree(real, ["codex"]) == sorted(
            [links["README.md"], links["codex/skills"]])
        assert _links_in_build_tree(real, []) == [links["README.md"]]
        assert _links_in_build_tree(real, ["claude"], top_level=False) == sorted(
            [links["claude/skills"], links["claude/commands/deep"]])
        assert _links_in_build_tree(real, ["codex"], top_level=False) == [links["codex/skills"]]
        assert _links_in_build_tree(real, [], top_level=False) == []

        if sys.platform == "win32":  # a directory spelt in another case is the same directory here
            links["Opencode/skills"] = real / "Opencode" / "skills"
            _make_dir_link(outside, links["Opencode/skills"])
            assert links["Opencode/skills"] in _links_in_build_tree(real, ["opencode"], top_level=False)
            assert links["Opencode/skills"] in _links_in_build_tree(real, ["OPENCODE"])

        whole = tmp_path / "whole-tree"
        _make_dir_link(real, whole)  # the build tree itself is a link
        assert _links_in_build_tree(whole, ["claude"]) == [whole]
        assert _links_in_build_tree(whole, ["claude"], top_level=False) == [whole]
        assert _links_in_build_tree(tmp_path / "not-built-yet", ["claude"]) == []

        # what was not seen cannot be vouched for — where the command's business goes
        _lock(monkeypatch, real / "claude" / "commands")
        for named in (["claude"], ["claude", "codex"]):
            with pytest.raises(PermissionError, match="Access is denied"):
                _links_in_build_tree(real, named)
        assert _links_in_build_tree(real, ["codex"], top_level=False) == [links["codex/skills"]], (
            "an unreadable directory of an agent that is not named is not this command's to judge")

        _lock(monkeypatch, real)  # the root itself
        with pytest.raises(PermissionError, match="Access is denied"):
            _links_in_build_tree(real, ["codex"])
    finally:
        for link in [*links.values(), tmp_path / "whole-tree"]:
            _remove_link(link)


def test_c16_with_links_nested_the_one_nearest_the_live_root_is_parked(tmp_path, capsys):
    """链接套链接：`live/skills` 指向 A，A/log 又指向 B。要 park 的是最外层那个。里层的链接只有穿过它
    才够得着——park 里层等于替别人动 A 里的东西，接着复制还会顺着外层链接写进 A。park 最外层之后目的地
    不存在了，里层的链接不在路径上，原样留着。"""
    from harness.cli import _deploy, _link_ancestors

    live = tmp_path / "live"
    live.mkdir()
    outer_target = tmp_path / "A"
    inner_target = tmp_path / "B"
    inner_target.mkdir()
    (inner_target / "x.md").write_text("new\n", encoding="utf-8")
    outer_target.mkdir()
    src = tmp_path / "build" / "x.md"
    src.parent.mkdir()
    src.write_text("new\n", encoding="utf-8")
    inner, outer = outer_target / "log", live / "skills"
    _make_dir_link(inner_target, inner)
    _make_dir_link(outer_target, outer)
    target = Target(agent="claude", kind="skills", src=str(src),
                    dest=str(live / "skills" / "log" / "x.md"), mode="copy")
    row = Row(target=target, observed=None, action=Action("noop", target, "same"))

    def rebuild():
        return [Row(target=target, observed=None, action=Action("deploy", target, "replanned after parking"))]

    ledger = Ledger.load(tmp_path / "m.json")
    try:
        assert _link_ancestors(live, target.dest) == [str(outer)]
        assert _deploy([row], ledger, tmp_path, apply=False, park_links=True,
                       live_roots={"claude": live}) == 0
        out = capsys.readouterr().out
        assert out.count("~ park-link") == 1 and str(outer) in out and str(inner) not in out
        assert "would change: 2 | asked: 0" in out

        assert _deploy([row], ledger, tmp_path, apply=True, record=True, park_links=True,
                       live_roots={"claude": live}, rebuild=rebuild) == 0
        assert "changes: 1 | parked: 1 | asked: 0" in capsys.readouterr().out
        assert not _is_link(live / "skills"), "the outer link was parked"
        assert _is_link(inner), "the link behind the link is not this deploy's to move"
        deployed = live / "skills" / "log" / "x.md"
        assert deployed.is_file() and not _is_link(deployed.parent)
        assert sorted(path.name for path in outer_target.iterdir()) == ["log"], "nothing was written through it"
        assert len(_parked(tmp_path, "skills")) == 1 and not _parked(tmp_path, "log")
    finally:
        _remove_link(outer)
        _remove_link(inner)
        for parked in _parked(tmp_path, "skills") + _parked(tmp_path, "log"):
            _remove_link(parked)


def test_c17_status_is_refused_while_the_build_tree_holds_a_link(tmp_path, monkeypatch, capsys):
    """build 的树里有链接时 `status` 也拒绝：exit 2，stderr 点名链接，stdout 为空（`--json` 也一样）。
    从前它照常出计划、exit 0——目标清单不穿过链接，那个 entry 就这样从报告里消失了。"""
    import shutil

    import harness.cli as cli

    repo = tmp_path / "repo"
    (repo / "state").mkdir(parents=True)
    shutil.copytree(REPO / "adapters", repo / "adapters")
    shutil.copy(REPO / "manifest.yaml", repo / "manifest.yaml")
    (repo / "build" / "claude" / "skills").mkdir(parents=True)
    (repo / "build" / "codex").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = repo / "build" / "claude" / "skills" / "legacy"
    _make_dir_link(outside, link)

    def must_not_plan(*args, **kwargs):
        raise AssertionError("status planned against a tree that holds a link")

    monkeypatch.setattr(cli, "build_targets", must_not_plan)
    try:
        for argv in (["status", "--agent", "claude"], ["status", "--agent", "claude", "--json"],
                     ["status", "--agent", "codex", "--agent", "claude"]):
            assert cli.main(["--repo", str(repo), *argv]) == 2, argv
            captured = capsys.readouterr()
            assert captured.out == "" and "status refused" in captured.err, (argv, captured)
            assert link.as_posix() in captured.err, (argv, captured)
    finally:
        _remove_link(link)


def test_c18_a_deploy_with_no_live_root_known_does_not_go_on(tmp_path):
    """`_deploy` 不知道某个 agent 的 live 根，就没法看目的地的路径上有没有链接。从前它悄悄跳过这一步
    照常部署；现在直接抛错——这是调用方的错，不是树的状态。"""
    from harness.cli import _deploy

    t = Target(agent="claude", kind="skills", src="s", dest=str(tmp_path / "live" / "skills" / "x.md"),
               mode="copy")
    row = Row(target=t, observed=None, action=Action("deploy", t, "absent"))
    ledger = Ledger.load(tmp_path / "m.json")
    for apply in (False, True):
        with pytest.raises(ValueError, match="no live root known for agent 'claude'"):
            _deploy([row], ledger, tmp_path, apply=apply, record=True)
    assert not (tmp_path / "state").exists() and not (tmp_path / "live").exists(), "nothing was written"


def test_c19_prune_reads_the_tree_without_entering_a_link(tmp_path):
    """build 的清理（去掉不再产出的文件，再收掉空目录）用的是同一次不进链接的遍历。`rglob` 会走进目录
    junction：链接指向的文件被当成过期产物删掉。链接本身既不删也不进；只装着一个链接的目录不算空。"""
    from harness.cli import _prune

    root = tmp_path / "build" / "claude"
    kept = root / "skills" / "x.md"
    stale = [root / "skills" / "old.md", root / "empty" / "gone.md", root / "only-a-link" / "gone.md"]
    for path in (kept, *stale):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("keep\n", encoding="utf-8")
    links = [root / "skills" / "legacy", root / "only-a-link" / "link"]
    try:
        try:
            for link in links:
                _make_dir_link(outside, link)
        except (OSError, NotImplementedError):
            pytest.skip("this host cannot create directory links")

        _prune(root, {kept.resolve()})
        assert kept.exists(), "what the build still produces stays"
        assert not any(path.exists() for path in stale), "what it no longer produces goes"
        assert not (root / "empty").exists(), "a directory left empty goes"
        assert (root / "only-a-link").is_dir(), "a directory that holds only a link is not empty"
        assert all(_is_link(link) for link in links), "a link is neither removed nor walked into"
        assert sorted(path.name for path in outside.iterdir()) == ["precious.txt"]
        assert (outside / "precious.txt").read_text(encoding="utf-8") == "keep\n"

        _prune(tmp_path / "not-built-yet", set())  # no tree: nothing to do, nothing said

        bare = tmp_path / "build" / "dsh"  # a build that leaves an agent nothing
        (bare / "x.md").parent.mkdir(parents=True)
        (bare / "x.md").write_text("x\n", encoding="utf-8")
        _prune(bare, set())
        assert bare.is_dir() and not any(bare.iterdir()), "emptied, but the agent's own directory stays"
    finally:
        for link in links:
            _remove_link(link)


def test_c20_status_names_a_link_on_a_destinations_path(tmp_path, monkeypatch, capsys):
    """按 junction 部署过的设备：链接后面的内容和 build 一致，每个目的地都是 noop，`status` 从前 exit 0——读起来是
    "没事可做"，而同一台设备上 deploy 被拒绝，直到 --park-links 把链接 park 掉。计划照旧（noop 是事实），
    链接在 stderr 点名，exit 1。`--json` 时 stdout 仍然只有计划。"""
    import json
    import pathlib
    import shutil

    import yaml

    import harness.cli as cli
    from harness.inspector import LocalFS

    home = tmp_path / "home"
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: home))  # no `~` reaches the real one
    repo = tmp_path / "repo"
    (repo / "state").mkdir(parents=True)
    shutil.copytree(REPO / "adapters", repo / "adapters")
    shutil.copy(REPO / "manifest.yaml", repo / "manifest.yaml")
    src = repo / "build" / "claude" / "skills" / "x.md"
    src.parent.mkdir(parents=True)
    src.write_text("x\n", encoding="utf-8")
    adapter = yaml.safe_load((repo / "adapters" / "claude" / "adapter.yaml").read_text(encoding="utf-8"))
    dest = cli.build_targets("claude", adapter, repo, home=home)[0].dest
    ledger = Ledger.load(repo / "state" / "deploy-manifest.json")  # deployed once, by record: every row is noop
    ledger.set_deploy("claude", dest, {"kind": "copy", "source": str(src), "sha": LocalFS().file_hash(str(src))})
    ledger.save()
    behind = tmp_path / "behind"
    behind.mkdir()
    (behind / "x.md").write_text("x\n", encoding="utf-8")
    link = home / ".claude" / "skills"
    named = f"! link {link} — on a destination's path: a deploy is refused until --park-links parks it"
    try:
        _make_dir_link(behind, link)
    except (OSError, NotImplementedError):
        pytest.skip("this host cannot create directory links")
    try:
        assert cli.main(["--repo", str(repo), "status", "--agent", "claude"]) == 1
        captured = capsys.readouterr()
        assert "summary: {'noop': 1}" in captured.out and captured.err.strip() == named, captured
        assert cli.main(["--repo", str(repo), "status", "--agent", "claude", "--json"]) == 1
        captured = capsys.readouterr()
        assert [row["kind"] for row in json.loads(captured.out)] == ["noop"], captured
        assert captured.err.strip() == named, captured
        assert (behind / "x.md").read_text(encoding="utf-8") == "x\n" and _is_link(link), "status moves nothing"
    finally:
        _remove_link(link)

    (link).mkdir()  # the same content as a plain directory: nothing left between the deploy and its destination
    (link / "x.md").write_text("x\n", encoding="utf-8")
    assert cli.main(["--repo", str(repo), "status", "--agent", "claude"]) == 0
    captured = capsys.readouterr()
    assert "summary: {'noop': 1}" in captured.out and captured.err == "", captured
