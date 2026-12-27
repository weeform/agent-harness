"""N1 契约测试 — 构建指纹（D7：build 不入库后，"忘了 build"必须被拦住）。

F1 没有指纹 → verify 失败（提示先 build）。
F2 build 之后 → fresh。
F3 改动 canonical → stale，且 detail 指出是哪个输入变了。
F4 指纹只覆盖构建输入（canonical / adapters / vars），不受 state/ 记录影响。
F10–F13、F18 指纹也覆盖构建输出：产物被改、被删、被手工放进 build/ 都不算 fresh；链接算它自己一个条目，不跟进去。
F14–F17 `--out` 按解析后的真实路径判断落点；deploy 在读取 live 之前就拒绝。
F19 build 的树里有链接就拒绝（写入和清理之前）：既不写也不清理，链接指向的目录原样不动。
F20 `build/` 自己是链接时不背书：其余检查都是穿过它读的，从前的结论是 fresh。
F21 树里有读不了的目录时 build / deploy / status 都拒绝，doctor 报 stale：`os.walk` 默认跳过它，里面的链接没人看见。
C    只管自己点名的 agent：别的 agent 树里读不了的目录不归它管；`build/` 自己读不了时三个都拒绝。
F22 指纹文件读不了时报 "unreadable"，不抛异常：`Path.exists()` 对 PermissionError 是会抛的。
"""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from harness.fingerprint import FINGERPRINT_NAME, compute, verify, write  # noqa: E402


def make_repo(tmp_path):
    (tmp_path / "canonical/commands").mkdir(parents=True)
    (tmp_path / "canonical/commands/x.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "adapters/opencode").mkdir(parents=True)
    (tmp_path / "adapters/opencode/adapter.yaml").write_text("id: opencode\n", encoding="utf-8")
    (tmp_path / "vars.yaml").write_text("{}\n", encoding="utf-8")
    (tmp_path / "manifest.yaml").write_text("agents: {}\n", encoding="utf-8")
    (tmp_path / "state").mkdir()
    (tmp_path / "state/deploy-manifest.json").write_text("{}\n", encoding="utf-8")
    return tmp_path


def test_f1_missing_fingerprint_is_not_fresh(tmp_path):
    repo = make_repo(tmp_path)
    fresh, detail = verify(repo)
    assert fresh is False and "build" in detail


def test_f2_fresh_after_write(tmp_path):
    repo = make_repo(tmp_path)
    write(repo, agents=["opencode"])
    assert (repo / "build" / FINGERPRINT_NAME).exists()
    assert verify(repo)[0] is True


def test_f3_input_change_makes_it_stale(tmp_path):
    repo = make_repo(tmp_path)
    write(repo, agents=["opencode"])
    (repo / "canonical/commands/x.md").write_text("x changed\n", encoding="utf-8")
    fresh, detail = verify(repo)
    assert fresh is False
    assert "stale" in detail and "canonical/commands/x.md" in detail


def test_f4_fingerprint_ignores_state_records(tmp_path):
    repo = make_repo(tmp_path)
    before = compute(repo)
    (repo / "state/deploy-manifest.json").write_text('{"schema": 2}\n', encoding="utf-8")
    assert compute(repo) == before


def test_f5_manifest_change_makes_it_stale(tmp_path):
    """manifest.yaml 决定哪些 adapter 参与构建 —— 它也是构建输入。"""
    repo = make_repo(tmp_path)
    write(repo, agents=["opencode"])
    (repo / "manifest.yaml").write_text("agents: {claude: {enabled: true}}\n", encoding="utf-8")
    fresh, detail = verify(repo)
    assert fresh is False
    assert "manifest.yaml" in detail


def test_f6_the_build_must_cover_the_agents_being_deployed(tmp_path):
    repo = make_repo(tmp_path)
    write(repo, agents=["opencode"])
    assert verify(repo, agents=["opencode"])[0] is True
    fresh, detail = verify(repo, agents=["opencode", "claude"])
    assert fresh is False
    assert "claude" in detail and "harness build" in detail
    write(repo, agents=["claude", "opencode"])
    assert verify(repo, agents=["claude"])[0] is True, "全量 build 覆盖新增的单 agent 部署"


def test_f7_device_values_are_a_build_input(tmp_path, monkeypatch):
    """环境里的设备值会被烘进产物，所以它也是构建输入。

    否则"在 claude 会话里 build、在裸 shell 里 deploy"会一路绿灯，而两者的产物不同
    （2026-11-04 的 `{{env:}}` env-first 改动之后）。
    """
    repo = make_repo(tmp_path)
    (repo / "vars.yaml").write_text(
        "paths:\n  workspace: C:/ws\n  work_area_default: personal\n", encoding="utf-8")
    write(repo, agents=["opencode"])
    assert verify(repo)[0] is True

    # 值相同、来源不同（env 而不是文件）→ 仍是 fresh：指纹只认值，否则同一台机器的
    # 两种会话会互相判 stale
    monkeypatch.setenv("WORK_AREA_DEFAULT", "personal")
    assert verify(repo)[0] is True, "同一组值：来源变了不算 stale"

    monkeypatch.setenv("WORK_AREA_DEFAULT", "work/acme")
    fresh, detail = verify(repo)
    assert fresh is False
    assert "WORK_AREA_DEFAULT: build=personal shell=work/acme" in detail, detail
    assert "rebuild in the shell you deploy from" in detail

    write(repo, agents=["opencode"])  # 按当前设备值重新 build 之后就一致
    assert verify(repo)[0] is True


def test_f8_a_fingerprint_without_device_values_asks_for_one_rebuild(tmp_path):
    """旧指纹没有 `device` 字段：报"重建一次"，而不是把缺失说成值不一致。"""
    repo = make_repo(tmp_path)
    write(repo, agents=["opencode"])
    path = repo / "build" / FINGERPRINT_NAME
    import json as _json

    data = _json.loads(path.read_text(encoding="utf-8"))
    data.pop("device")
    data["inputs"].pop("@device")
    path.write_text(_json.dumps(data), encoding="utf-8")

    fresh, detail = verify(repo)
    assert fresh is False
    assert "predates device-value tracking" in detail, detail


REPO = Path(__file__).resolve().parents[1]


def _full_repo(tmp_path):
    """`render` needs every build input, so copy the real ones into a throwaway repo."""
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("manifest.yaml", "vars.yaml"):
        shutil.copy(REPO / name, repo / name)
    for name in ("adapters", "canonical"):
        shutil.copytree(REPO / name, repo / name, ignore=shutil.ignore_patterns("__pycache__"))
    (repo / "state").mkdir()
    (repo / "state/vars.local.yaml").write_text(
        "paths:\n  workspace: C:/ws\n  work_area_default: personal\n", encoding="utf-8")
    return repo


def test_f9_build_out_does_not_vouch_for_the_repos_own_tree(tmp_path):
    """`build --out <dir>` 把产物写到别处：仓库自己的 build/ 没被重建，就不能被重新背书。

    旧行为：无论写到哪里，都重写 build/.fingerprint.json 并清理 build/ —— 一棵过期树就此显示 fresh。
    """
    from harness.cli import main

    repo = _full_repo(tmp_path)
    assert main(["--repo", str(repo), "build"]) == 0
    fingerprint = repo / "build" / FINGERPRINT_NAME
    before = fingerprint.read_bytes()
    assert verify(repo)[0] is True

    stale = repo / "build/claude/agents/zz-stale.md"
    stale.write_text("left over from an earlier build\n", encoding="utf-8")
    (repo / "vars.yaml").write_text(
        (repo / "vars.yaml").read_text(encoding="utf-8") + "# touched\n", encoding="utf-8")
    assert verify(repo)[0] is False, "an input changed and the tree was not rebuilt"

    out = tmp_path / "elsewhere"
    assert main(["--repo", str(repo), "build", "--out", str(out)]) == 0
    assert (out / "build/opencode/AGENTS.md").exists()
    assert fingerprint.read_bytes() == before, "--out must not rewrite the repo's fingerprint"
    assert verify(repo)[0] is False, "the repo's own tree is still the one built before the change"
    assert stale.exists(), "nor prune it"

    assert main(["--repo", str(repo), "build"]) == 0
    assert verify(repo)[0] is True, "a real build does vouch for the tree"
    assert not stale.exists()


PRODUCED = ("build/opencode/AGENTS.md", "build/opencode/commands/x.md")


def _built(repo, produced=PRODUCED):
    """Put `produced` under build/ and record a fingerprint for exactly that tree."""
    for rel in produced:
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rel + "\n", encoding="utf-8")
    write(repo, agents=["opencode"], produced=produced)


def test_f10_the_fingerprint_covers_what_the_build_wrote(tmp_path):
    """输入相同只说明没人改过源文件，说明不了即将部署的那些文件：产物也被记录。"""
    repo = make_repo(tmp_path)
    _built(repo)
    assert verify(repo)[0] is True
    recorded = json.loads((repo / "build" / FINGERPRINT_NAME).read_text(encoding="utf-8"))["outputs"]
    assert sorted(recorded) == sorted(PRODUCED)

    (repo / PRODUCED[0]).write_text("edited by hand\n", encoding="utf-8")
    fresh, detail = verify(repo)
    assert fresh is False and "changed after the build" in detail and PRODUCED[0] in detail


def test_f11_a_file_nothing_produced_is_not_vouched(tmp_path):
    """deploy 按 adapter 的 entries 整目录拷贝：手工放进 build/ 的文件会被原样部署出去。"""
    repo = make_repo(tmp_path)
    _built(repo)
    dropped = repo / "build/opencode/commands/dropped.md"
    dropped.write_text("dropped in by hand\n", encoding="utf-8")
    fresh, detail = verify(repo)
    assert fresh is False and "1 extra" in detail and "build/opencode/commands/dropped.md" in detail

    dropped.unlink()
    cache = repo / "build/opencode/commands/__pycache__"
    cache.mkdir()
    (cache / "x.cpython-312.pyc").write_bytes(b"\x00")
    fresh, detail = verify(repo)
    assert fresh is False and "__pycache__/x.cpython-312.pyc" in detail, "deploy would copy that too"

    shutil.rmtree(cache)
    (repo / PRODUCED[1]).unlink()
    fresh, detail = verify(repo)
    assert fresh is False and "1 missing" in detail and PRODUCED[1] in detail

    shutil.rmtree(repo / "build/opencode")  # a whole agent's tree, gone
    fresh, detail = verify(repo)
    assert fresh is False and f"{len(PRODUCED)} missing" in detail, detail

    _built(repo)  # a rebuild vouches for the tree as it then stands
    assert verify(repo)[0] is True


def test_f12_an_agent_that_was_not_built_is_not_examined(tmp_path):
    """它的产物也没有被背书：verify(agents=[...]) 会先说出这一点。"""
    repo = make_repo(tmp_path)
    _built(repo)
    (repo / "build/claude").mkdir()
    (repo / "build/claude/anything.md").write_text("from an older build\n", encoding="utf-8")
    assert verify(repo)[0] is True
    assert verify(repo, agents=["claude"])[0] is False


def test_f13_a_fingerprint_without_outputs_asks_for_one_rebuild(tmp_path):
    repo = make_repo(tmp_path)
    _built(repo)
    path = repo / "build" / FINGERPRINT_NAME
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["outputs"]
    path.write_text(json.dumps(data), encoding="utf-8")
    fresh, detail = verify(repo)
    assert fresh is False and "predates output tracking" in detail, detail


def test_f14_out_is_judged_by_where_it_resolves(tmp_path, monkeypatch):
    """`--out` 的落点按解析后的真实路径判断，不看写法：仓库自己的 build/ 经相对路径、经链接
    到达，都是仓库自己的构建；落在它内部则没有任何东西会清理或背书。"""
    import os
    import sys

    from harness.cli import _out_lands

    repo = tmp_path / "repo"
    (repo / "build").mkdir(parents=True)
    assert _out_lands(repo, str(repo)) == "in-place"
    assert _out_lands(repo, str(repo / "build" / "..")) == "in-place"
    monkeypatch.chdir(repo)
    assert _out_lands(repo, ".") == "in-place"
    assert _out_lands(repo, "build/inspect") == "inside"
    assert _out_lands(repo, str(tmp_path / "elsewhere")) == "elsewhere"

    link = tmp_path / "link"
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(repo), str(link))  # needs no privilege, unlike a symlink
        else:
            os.symlink(repo, link)
    except (OSError, AttributeError) as exc:
        import pytest

        pytest.skip(f"this machine cannot create a directory link: {exc}")
    assert _out_lands(repo, str(link)) == "in-place"


def test_f15_build_out_pointing_at_the_repository_is_an_ordinary_build(tmp_path, capsys):
    """`--out` 指向仓库自身：以前会按另一套设备值改写默认产物，却保留旧指纹，切回原设备后
    依然显示 fresh。现在它就是一次普通 build：产物被改写，指纹跟着走。"""
    from harness.cli import main

    repo = _full_repo(tmp_path)
    assert main(["--repo", str(repo), "build"]) == 0
    fingerprint = repo / "build" / FINGERPRINT_NAME
    built_for_personal = fingerprint.read_bytes()
    stale = repo / "build/claude/agents/zz-stale.md"
    stale.write_text("left over from an earlier build\n", encoding="utf-8")

    (repo / "state/vars.local.yaml").write_text(
        "paths:\n  workspace: C:/ws\n  work_area_default: work/acme\n", encoding="utf-8")
    assert main(["--repo", str(repo), "build", "--out", str(repo)]) == 0
    assert "building in place" in capsys.readouterr().out
    assert fingerprint.read_bytes() != built_for_personal, "the tree was rewritten for another device"
    assert not stale.exists(), "an in-place build prunes what it no longer produces, like any other"

    (repo / "state/vars.local.yaml").write_text(
        "paths:\n  workspace: C:/ws\n  work_area_default: personal\n", encoding="utf-8")
    assert verify(repo)[0] is False, "a tree baked for work/acme must not pass on a personal device"


def test_f16_build_out_inside_the_build_tree_is_refused(tmp_path, capsys):
    from harness.cli import main

    repo = _full_repo(tmp_path)
    out = repo / "build" / "inspect"
    assert main(["--repo", str(repo), "build", "--out", str(out)]) == 2
    assert "resolves inside the repository's own build tree" in capsys.readouterr().err
    assert not (repo / "build").exists(), "a refused build writes nothing"


def test_f17_deploy_refuses_a_tree_changed_after_the_build(tmp_path, monkeypatch, capsys):
    """多出来的文件就在 adapter 拥有的 entries 目录下：没有这道闸，deploy 会把它拷出去。"""
    import harness.cli as cli

    repo = _full_repo(tmp_path)
    assert cli.main(["--repo", str(repo), "build"]) == 0
    dropped = repo / "build/opencode/commands/zz-dropped.md"
    dropped.write_text("---\ndescription: dropped in by hand\n---\n", encoding="utf-8")

    def must_not_plan(*args, **kwargs):
        raise AssertionError("deploy planned against a tree the fingerprint does not cover")

    monkeypatch.setattr(cli, "build_targets", must_not_plan)
    code = cli.main(["--repo", str(repo), "deploy", "--agent", "opencode", "--dry-run", "--no-env"])
    assert code == 2
    assert "build/opencode/commands/zz-dropped.md" in capsys.readouterr().err

    # the agents asked for are the ones the fingerprint has to cover
    assert cli.main(["--repo", str(repo), "build", "--agent", "claude"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(cli, "build_targets", lambda *args, **kwargs: [])
    deploy = ["--repo", str(repo), "deploy", "--dry-run", "--no-env", "--agent"]
    assert cli.main([*deploy, "opencode"]) == 2
    assert "does not cover ['opencode']" in capsys.readouterr().err
    assert cli.main([*deploy, "claude"]) == 2
    assert "does not cover" not in capsys.readouterr().err


def test_f18_a_link_in_the_tree_is_an_entry_of_its_own(tmp_path):
    """树里出现链接，本身就是"构建之后被动过"：build 只写文件，不写链接。校验按它自己的路径报出来，
    不跟进去看它指向什么；deploy 枚举目标时同样不跟，所以链接后面的文件既不被背书，也不会被部署出去。"""
    from harness.cli import build_targets

    repo = make_repo(tmp_path)
    _built(repo, produced=PRODUCED[:1])
    assert verify(repo)[0] is True
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "planted.md").write_text("planted\n", encoding="utf-8")
    empty = tmp_path / "empty"
    empty.mkdir()
    try:
        _make_link(repo / "build/opencode/skills", outside)  # leads to a file
        fresh, detail = verify(repo)
        assert fresh is False and "1 link(s)" in detail and "build/opencode/skills" in detail, detail
        assert "planted.md" not in detail, "what a link points at is not this tree's to report"

        _make_link(repo / "build/opencode/commands/legacy", empty)  # leads to nothing: still a link
        fresh, detail = verify(repo)
        assert fresh is False and "2 link(s)" in detail
        assert "build/opencode/commands/legacy" in detail, detail
        assert "remove the link and run `harness build`" in detail, detail

        (repo / "build/opencode/AGENTS.md").write_text("edited\n", encoding="utf-8")  # stale in three ways
        (repo / "build/opencode/extra.md").write_text("extra\n", encoding="utf-8")
        fresh, detail = verify(repo)
        assert fresh is False and "1 edited" in detail and "1 extra file(s)" in detail, detail
        assert detail.index("build/opencode/skills") < detail.index("build/opencode/AGENTS.md"), (
            "a link leads the sample: of what was changed, it is the one thing a rebuild would not fix")

        adapter = {"home_dir": str(tmp_path / "home"),
                   "targets": [{"entries": ["AGENTS.md", "commands", "skills"]}]}
        listed = [Path(t.src).relative_to(repo).as_posix()
                  for t in build_targets("opencode", adapter, repo, home=tmp_path)]
        assert listed == ["build/opencode/AGENTS.md"], "deploy enumerates nothing through a link"

        # an entry that is a link to a file is not a build file either, where the host can make one
        import os

        try:
            os.symlink(outside / "planted.md", repo / "build/opencode/notes.md")
        except OSError:
            pass  # no privilege for symlinks here; the directory links above needed none
        else:
            adapter["targets"][0]["entries"].append("notes.md")
            assert [Path(t.src).name for t in build_targets("opencode", adapter, repo, home=tmp_path)] == [
                "AGENTS.md"], "a link to a file is not deployed as if it were a build file"
    finally:
        _remove_links(repo / "build")


def _make_link(link, target):
    """A directory link: a symlink where the host can make one, else a junction (Windows only)."""
    import os
    import sys

    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            raise
        import _winapi

        _winapi.CreateJunction(str(target), str(link))


def _remove_links(root):
    """Every link under `root`, removed as a link — never what it points at."""
    import contextlib
    import os

    from harness.inspector import list_tree

    for link in list_tree(Path(root))[1]:
        with contextlib.suppress(OSError):
            os.unlink(link) if os.path.islink(link) else os.rmdir(link)


def test_f19_a_build_is_refused_while_its_tree_holds_a_link(tmp_path, monkeypatch, capsys):
    """build 会写进自己的树，也会清理它。树里有一个链接时，写入和清理都会落到链接指向的地方：
    junction 指向的外部文件就这样被当成过期产物删掉（2026-12-26 复现）。所以写第一个文件之前先把
    树读一遍，遇到链接就拒绝——外部目录必须原样不动，自己的树也一个字节不改。"""
    import harness.cli as cli
    from harness.inspector import is_link, list_tree

    def snapshot(root):
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in list_tree(root)[0]}

    repo = _full_repo(tmp_path)
    assert cli.main(["--repo", str(repo), "build"]) == 0
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "note.md").write_text("not the build's to delete\n", encoding="utf-8")
    try:
        link = repo / "build/claude/skills/legacy"
        _make_link(link, outside)
        before = snapshot(repo / "build")
        for argv in (["build"], ["build", "--dry-run"], ["build", "--agent", "claude"]):
            assert cli.main(["--repo", str(repo), *argv]) == 2, argv
            err = capsys.readouterr().err
            assert "build refused" in err and "build/claude/skills/legacy" in err, err
        assert snapshot(repo / "build") == before, "a refused build neither writes nor prunes"
        assert (outside / "note.md").read_text(encoding="utf-8") == "not the build's to delete\n"
        fresh, detail = verify(repo)
        assert fresh is False and "build/claude/skills/legacy" in detail, "the tree is stale as well"

        # deploy refuses the same tree before it reads live, and --force does not carry it past:
        # enumerating a tree that holds a link would leave the whole entry out of live, unmentioned
        def must_not_plan(*args, **kwargs):
            raise AssertionError("deploy planned against a tree that holds a link")

        monkeypatch.setattr(cli, "build_targets", must_not_plan)
        for extra in ([], ["--force"]):
            refused = ["deploy", "--agent", "claude", "--dry-run", "--no-env", *extra]
            assert cli.main(["--repo", str(repo), *refused]) == 2, refused
            assert "build/claude/skills/legacy" in capsys.readouterr().err
        _remove_links(repo / "build")

        # where the link sits does not matter: a file symlink, the top level, an agent's root
        try:
            import os

            os.symlink(outside / "note.md", repo / "build/claude/skills/note.md")
        except OSError:
            pass  # this host cannot make file symlinks; the links below need no privilege
        _make_link(repo / "build/claude/commands/legacy", outside)
        assert cli.main(["--repo", str(repo), "build", "--agent", "claude"]) == 2
        err = capsys.readouterr().err
        assert "build/claude/commands/legacy" in err, err
        _remove_links(repo / "build")

        _make_link(repo / "build/README.md", outside)  # top level, where the prune removes leftovers
        assert cli.main(["--repo", str(repo), "build"]) == 2
        assert "build/README.md" in capsys.readouterr().err
        _remove_links(repo / "build")

        shutil.rmtree(repo / "build/dsh")
        _make_link(repo / "build/dsh", outside)  # an agent's whole tree
        assert cli.main(["--repo", str(repo), "build"]) == 2
        assert "build/dsh" in capsys.readouterr().err
        _remove_links(repo / "build")
        assert (outside / "note.md").read_text(encoding="utf-8") == "not the build's to delete\n"

        # the tree of an agent this build does not touch is not this build's to judge
        _make_link(repo / "build/codex/skills/legacy", outside)
        assert cli.main(["--repo", str(repo), "build", "--agent", "claude"]) == 0
        assert is_link(repo / "build/codex/skills/legacy"), "left alone: it is not this build's tree"

        out = tmp_path / "elsewhere"
        assert cli.main(["--repo", str(repo), "build", "--out", str(out)]) == 0
        _make_link(out / "build/claude/skills/legacy", outside)
        assert cli.main(["--repo", str(repo), "build", "--out", str(out)]) == 2
        assert "build/claude/skills/legacy" in capsys.readouterr().err
        _remove_links(out / "build")

        shutil.move(str(repo / "build"), str(tmp_path / "real-build"))
        _make_link(repo / "build", tmp_path / "real-build")  # the build tree itself
        for argv in (["build"], ["deploy", "--agent", "claude", "--dry-run", "--no-env", "--force"]):
            assert cli.main(["--repo", str(repo), *argv]) == 2, argv
            assert "refused" in capsys.readouterr().err
    finally:
        _remove_links(repo / "build")
        _remove_links(tmp_path / "elsewhere" / "build")

    assert cli.main(["--repo", str(repo), "build"]) == 0, "a clean tree builds again"
    assert verify(repo)[0] is True


def test_f20_a_build_tree_that_is_itself_a_link_is_not_vouched_for(tmp_path):
    """`build/` 自己是链接：其余的检查全都穿过它去读，读到的正是它指向的那棵树——从前的结论是 fresh，
    deploy 也就照常部署。指纹背书的必须是仓库里这棵树，所以链接本身先被判。"""
    repo = make_repo(tmp_path)
    _built(repo)
    assert verify(repo)[0] is True
    shutil.move(str(repo / "build"), str(tmp_path / "elsewhere"))
    _make_link(repo / "build", tmp_path / "elsewhere")
    try:
        fresh, detail = verify(repo)
        assert fresh is False, "whatever the link leads to, it is not the tree the build wrote"
        assert "build/ is a " in detail and "remove the link and run `harness build`" in detail, detail
    finally:
        _remove_links(tmp_path)


def _lock_out(monkeypatch, folder):
    """Make `folder` look like a directory this process may not read."""
    import os

    real, denied = os.scandir, os.path.normcase(str(folder))

    def scandir(path="."):
        if os.path.normcase(os.path.abspath(os.fspath(path))) == denied:
            raise PermissionError(13, "Access is denied", os.fspath(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", scandir)


def test_f21_a_build_tree_that_cannot_be_read_is_refused(tmp_path, monkeypatch, capsys):
    """读不了的目录（权限、没挂上的盘）`os.walk` 默认跳过：里面的链接没人看见，build 照样写进去、
    清起来。所以 build / deploy / status 读这棵树时，读不了就拒绝——没看见的不能担保，--force 也不行。"""
    import harness.cli as cli

    repo = _full_repo(tmp_path)
    assert cli.main(["--repo", str(repo), "build"]) == 0
    capsys.readouterr()  # what the good build printed is not the refusal's to explain
    _lock_out(monkeypatch, repo / "build" / "claude" / "skills")
    for argv in (["build"], ["build", "--dry-run"],
                 ["deploy", "--agent", "claude", "--dry-run", "--no-env", "--force"],
                 ["status", "--agent", "claude"], ["status", "--agent", "claude", "--json"]):
        assert cli.main(["--repo", str(repo), *argv]) == 2, argv
        captured = capsys.readouterr()
        assert "cannot be read" in captured.err and "Access is denied" in captured.err, (argv, captured)
        if argv[0] == "status":
            assert captured.out == "", "a refused status prints no plan, --json or not"

    # what the four above refuse, doctor must not call fresh
    fresh, detail = verify(repo)
    assert fresh is False and "cannot be read" in detail and "build/claude/skills" in detail, detail
    assert cli.main(["--repo", str(repo), "doctor"]) == 1
    out = capsys.readouterr().out
    assert "FAIL build is fresh" in out and "cannot be read" in out, out

    # the tree of an agent a command does not name is not that command's to judge
    monkeypatch.setattr(cli, "build_targets", lambda *args, **kwargs: [])
    assert cli.main(["--repo", str(repo), "status", "--agent", "codex"]) == 0
    assert "cannot be read" not in capsys.readouterr().err
    assert cli.main(["--repo", str(repo), "build", "--agent", "codex"]) == 0
    assert "refused" not in capsys.readouterr().err

    _lock_out(monkeypatch, repo / "build")  # the root itself: nobody may vouch for a tree it cannot list
    for argv in (["build"], ["build", "--dry-run"],
                 ["deploy", "--agent", "codex", "--dry-run", "--no-env", "--force"],
                 ["status", "--agent", "codex"]):
        assert cli.main(["--repo", str(repo), *argv]) == 2, argv
        assert "cannot be read" in capsys.readouterr().err, argv
    fresh, detail = verify(repo)
    assert fresh is False and "build/ cannot be read" in detail, detail
    assert cli.main(["--repo", str(repo), "doctor"]) == 1  # not fresh; doctor names an earlier reason here
    assert "FAIL build is fresh" in capsys.readouterr().out


def test_f22_a_fingerprint_that_cannot_be_read_is_reported_not_raised(tmp_path, monkeypatch):
    """`build/` 上的拒绝权限继承给了里面的指纹文件：`Path.exists()` 遇到 PermissionError 不返回 False 而是直接抛出，
    doctor 就此崩掉。读不了的指纹和格式坏的指纹一样报出来：build 不新鲜，原因写明。"""
    import pathlib

    repo = make_repo(tmp_path)
    _built(repo)
    real = pathlib.Path.read_text

    def read_text(self, *args, **kwargs):
        if self.name == FINGERPRINT_NAME:
            raise PermissionError(13, "Access is denied", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    fresh, detail = verify(repo)
    assert fresh is False and detail.startswith("fingerprint unreadable: "), detail
    assert "Access is denied" in detail, detail
