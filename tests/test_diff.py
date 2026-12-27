"""N2 契约测试 — `harness.diff`（build ↔ live 只读比对）。

D1 一致 → same。
D2 build 有、live 无 → missing。
D3 内容不同 → differs；live 是链接/目录 → 也算 differs（并说明形态）。
D4 live 在**受管目录内**有、build 没有 → orphan（拷贝部署不会删除，所以必须被看见）。
D5 受管白名单外的路径不参与比对（例如 ~/.claude/projects/）。
D6 纯读：比对过程不写盘。
D7 `ignore_orphans` 的前缀过滤在 CLI 层：diff 自己不忽略，把 orphan 列全。
D8 悬空的链接也算 orphan：`is_file()` 跟随链接，会看不见它。
D9 orphan 只报叶子文件：受管目录和它的子目录不是 orphan。
D10 junction 算链接：悬空的是 orphan，落在 build 文件的位置上是 differs（`is_symlink()` 看不见它）。
D11 受管目录里的链接算自己那一个条目：它指向的文件不列、不算 orphan。
D12 build 的文件落在 live 链接的下面：文件只读地穿过链接比对，链接本身不是 orphan（它归 --park-links）。
D13 build 树里的链接不比对，它下面的 live 也不评：这种树 build / deploy / status 都拒绝。
D14 build 树里读不了的目录按 differs 报出来，它下面的 live 不评：从前这一段 diff 什么都不说。
"""

import contextlib
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from harness.diff import DiffRow, report, summarise  # noqa: E402


def build(tmp_path):
    root = tmp_path / "build" / "agent"
    (root / "commands").mkdir(parents=True)
    (root / "commands/a.md").write_text("a\n", encoding="utf-8")
    (root / "commands/b.md").write_text("b\n", encoding="utf-8")
    live = tmp_path / "live"
    (live / "commands").mkdir(parents=True)
    return root, live


def test_d1_same(tmp_path):
    root, live = build(tmp_path)
    (live / "commands/a.md").write_text("a\n", encoding="utf-8")
    (live / "commands/b.md").write_text("b\n", encoding="utf-8")
    assert summarise(report(root, live, ["commands"])) == {"same": 2}


def test_d2_missing(tmp_path):
    root, live = build(tmp_path)
    (live / "commands/a.md").write_text("a\n", encoding="utf-8")
    rows = report(root, live, ["commands"])
    assert [r.state for r in rows if r.rel.endswith("b.md")] == ["missing"]


def test_d3_differs_content_and_shape(tmp_path):
    root, live = build(tmp_path)
    (live / "commands/a.md").write_text("changed\n", encoding="utf-8")
    (live / "commands").joinpath("b.md").mkdir()
    states = {r.rel: r.state for r in report(root, live, ["commands"])}
    assert states["commands/a.md"] == "differs"
    assert states["commands/b.md"] == "differs"


def test_d4_orphans_inside_owned_dirs(tmp_path):
    root, live = build(tmp_path)
    for name in ("a.md", "b.md"):
        (live / "commands" / name).write_text(name.split(".")[0] + "\n", encoding="utf-8")
    (live / "commands/old.md").write_text("old\n", encoding="utf-8")
    rows = report(root, live, ["commands"])
    orph = [r.rel for r in rows if r.state == "orphan"]
    assert orph == ["commands/old.md"]


def test_d5_outside_the_allowlist_is_not_compared(tmp_path):
    root, live = build(tmp_path)
    (live / "projects/x/memory").mkdir(parents=True)
    (live / "projects/x/memory/MEMORY.md").write_text("m\n", encoding="utf-8")
    rows = report(root, live, ["commands"])
    assert all("projects" not in r.rel for r in rows)


def test_d6_diff_never_writes(tmp_path):
    root, live = build(tmp_path)
    before = sorted(p.as_posix() for p in live.rglob("*"))
    report(root, live, ["commands"])
    assert sorted(p.as_posix() for p in live.rglob("*")) == before


def test_d7_ignored_orphans_are_the_cli_s_filters_business(tmp_path):
    """diff 本身不做忽略；白名单过滤在 CLI 层（这里是它的契约：前缀匹配）。"""
    root, live = build(tmp_path)
    (live / "commands/old.md").write_text("old\n", encoding="utf-8")
    rows = report(root, live, ["commands"])
    orphans = [r.rel for r in rows if r.state == "orphan"]
    assert orphans == ["commands/old.md"]
    ignore = ("commands/old",)
    kept = [r for r in rows if not (r.state == "orphan" and r.rel.startswith(ignore))]
    assert not [r for r in kept if r.state == "orphan"]


def test_d8_a_dangling_link_is_an_orphan(tmp_path):
    """链接目标没了也是 live 占了位置：is_file() 跟随链接会返回 False，不能因此看不见它。

    2026-11-03：迁移后的设备在 commands/ 留下 16 个旧命名断链，diff 报 0 orphan，
    --park-orphans 也就永远收不掉。
    """
    root, live = build(tmp_path)
    for name in ("a.md", "b.md"):
        (live / "commands" / name).write_text(name.split(".")[0] + "\n", encoding="utf-8")
    stale = live / "commands" / "old.md"
    try:
        stale.symlink_to(tmp_path / "gone.md")
    except (OSError, NotImplementedError):
        pytest.skip("this host cannot create file symlinks")
    rows = report(root, live, ["commands"])
    assert [r.rel for r in rows if r.state == "orphan"] == ["commands/old.md"]
    assert all(r.state == "same" for r in rows if r.rel != "commands/old.md")


def test_d9_orphan_rows_are_files_not_directories(tmp_path):
    """受管目录本身不是 orphan —— 只看叶子文件，否则每个子目录都会被报一遍。"""
    root, live = build(tmp_path)
    for name in ("a.md", "b.md"):
        (live / "commands" / name).write_text(name.split(".")[0] + "\n", encoding="utf-8")
    (live / "commands" / "nested" / "extra.md").parent.mkdir(parents=True)
    (live / "commands" / "nested" / "extra.md").write_text("x\n", encoding="utf-8")
    orphans = [r.rel for r in report(root, live, ["commands"]) if r.state == "orphan"]
    assert orphans == ["commands/nested/extra.md"]


def test_d10_a_junction_is_judged_at_its_own_path(tmp_path):
    """`is_symlink()` 对 junction 为 False，判定只能来自 `inspector.is_junction`——它按 reparse tag
    判断，3.11 上同样成立；从前的 fallback 在那里看不见 junction。目标为空或已消失的 junction：
    build 没有对应文件时是 orphan，有对应文件时是 differs。"""
    if sys.platform != "win32":
        pytest.skip("directory junctions exist on Windows only")
    import contextlib
    import os
    import shutil

    import _winapi

    root, live = build(tmp_path)
    for name in ("a.md", "b.md"):
        (live / "commands" / name).write_text(name.split(".")[0] + "\n", encoding="utf-8")
    links = []  # three junctions: one where build has nothing, two where build has a file
    try:
        for name, target in (("old-link", "gone"), ("c.md", "elsewhere"), ("d.md", "gone")):
            (tmp_path / target).mkdir(exist_ok=True)
            if name != "old-link":
                (root / "commands" / name).write_text(name.split(".")[0] + "\n", encoding="utf-8")
            junction = live / "commands" / name
            try:
                _winapi.CreateJunction(str(tmp_path / target), str(junction))
            except OSError as exc:
                pytest.skip(f"this host cannot create a junction: {exc}")
            links.append(junction)
        shutil.rmtree(tmp_path / "gone")  # two of the three now point at nothing

        rows = report(root, live, ["commands"])
        assert [r.rel for r in rows if r.state == "orphan"] == ["commands/old-link"]
        # a junction where a build file belongs — its target there or gone — is a difference
        # that names its shape: never `same`, never `missing`
        at_build_paths = [(r.rel, r.state, r.detail) for r in rows
                          if r.rel in ("commands/c.md", "commands/d.md")]
        assert at_build_paths == [
            ("commands/c.md", "differs", "live is a junction"),
            ("commands/d.md", "differs", "live is a junction")]
        assert all(r.state == "same" for r in rows
                   if r.rel not in ("commands/old-link", "commands/c.md", "commands/d.md"))
    finally:
        for junction in links:  # a failed assertion must not leave a junction behind
            with contextlib.suppress(FileNotFoundError):
                os.rmdir(junction)


def _make_dir_link(target, link):
    """A directory link of either kind, or `None` where this host can make neither."""
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
        else:
            os.symlink(str(target), str(link), target_is_directory=True)
    except (OSError, NotImplementedError):
        return None
    return link


def _remove(link):
    with contextlib.suppress(OSError):
        os.unlink(link) if os.path.islink(link) else os.rmdir(link)


def test_d11_a_link_inside_an_owned_directory_is_one_entry(tmp_path):
    """受管目录里的目录链接算它自己那一个条目，它指向的文件不是 orphan。从前的扫描会走进去：
    在按 junction 部署过的设备上，被列成 orphan 的就是本仓库 canonical/ 里的源文件，
    `--park-orphans` 接着会把它们搬走。"""
    root, live = build(tmp_path)
    for name in ("a.md", "b.md"):
        (live / "commands" / name).write_text(name.split(".")[0] + "\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("keep\n", encoding="utf-8")
    made = []
    try:
        for kind in ("junction", "sym"):
            if kind == "junction" and sys.platform != "win32":
                continue
            link = live / "commands" / f"legacy-{kind}"
            try:
                if kind == "junction":
                    _make_dir_link(outside, link)
                else:
                    os.symlink(str(outside), str(link), target_is_directory=True)
            except (OSError, NotImplementedError):
                continue  # this host cannot make that kind of link
            made.append(link)
        if not made:
            pytest.skip("this host can make no directory link")

        rows = report(root, live, ["commands"])
        assert sorted(r.rel for r in rows if r.state == "orphan") == sorted(
            f"commands/{link.name}" for link in made)
        assert not any("precious" in r.rel for r in rows), "what a link points at is not listed"
        for row in rows:
            if row.state == "orphan":
                assert "not listed" in row.detail, row
                assert ("junction" in row.detail) == (not os.path.islink(live / row.rel)), row

        # an owned entry that is itself a link, with no build file below it: one orphan, named as one
        shape = "junction" if sys.platform == "win32" else "symlink"
        top = _make_dir_link(outside, live / "whole")
        made.append(top)
        assert [(r.rel, r.state, r.detail) for r in report(root, live, ["commands", "whole"])
                if r.rel == "whole"] == [
            ("whole", "orphan", f"live has it, build does not; a {shape}, and what it points at is not listed")]
    finally:
        for link in made:
            _remove(link)


def test_d12_build_files_below_a_live_link_are_compared_and_the_link_is_not_an_orphan(tmp_path):
    """按 junction 部署过的设备：live/commands/deep 是链接，build 的文件落在它下面。文件只读地穿过
    链接比对（这是它知道链接里已经是新内容的唯一途径）。链接本身从前被报成 orphan，
    `--park-orphans` 就会把它当孤儿——它其实归 --park-links。"""
    root, live = build(tmp_path)
    (root / "commands" / "deep").mkdir()
    (root / "commands" / "deep" / "x.md").write_text("x\n", encoding="utf-8")
    for name in ("a.md", "b.md"):
        (live / "commands" / name).write_text(name.split(".")[0] + "\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.md").write_text("x\n", encoding="utf-8")
    link = _make_dir_link(outside, live / "commands" / "deep")
    if link is None:
        pytest.skip("this host can make no directory link")
    try:
        rows = {r.rel: r for r in report(root, live, ["commands"])}
        assert rows["commands/deep/x.md"].state == "same", rows["commands/deep/x.md"]
        assert [rel for rel, row in rows.items() if row.state == "orphan"] == []
        assert rows["commands/deep"].state == "differs", "the link is --park-links' to park"
        assert ("live is a " in rows["commands/deep"].detail
                and "compared through it" in rows["commands/deep"].detail), rows["commands/deep"]
    finally:
        _remove(link)


def test_d13_a_link_in_the_build_tree_is_compared_with_nothing(tmp_path):
    """build 树里有链接：这种树 build / deploy / status 都拒绝。只读的 diff 不拒绝，但也不假装比过——
    链接按 differs 报出来，它下面的 live 文件不评，从前它们被报成 orphan。"""
    root, live = build(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("keep\n", encoding="utf-8")
    made = [link for link in (_make_dir_link(outside, root / "legacy"),      # where an entry stands
                              _make_dir_link(outside, root / "whole"),       # ditto
                              _make_dir_link(outside, root / "commands" / "old"))  # below an entry
            if link is not None]
    if len(made) != 3:
        for link in made:
            _remove(link)
        pytest.skip("this host can make no directory link")
    try:
        (live / "legacy").mkdir()
        (live / "legacy" / "note.md").write_text("only in live\n", encoding="utf-8")  # stale below the link
        (live / "commands" / "old").mkdir()
        (live / "commands" / "old" / "note.md").write_text("only in live\n", encoding="utf-8")
        expected = ("differs", f"build is a {'junction' if sys.platform == 'win32' else 'symlink'}: "
                               "what it points at is not compared")
        rows = {r.rel: r for r in report(root, live, ["commands", "legacy", "whole"])}
        assert [(rel, rows[rel].state, rows[rel].detail) for rel in ("legacy", "whole", "commands/old")] == [
            ("legacy", *expected), ("whole", *expected), ("commands/old", *expected)]
        assert not any(rel.endswith("note.md") for rel in rows), "live below a link in the build tree is not judged"
        assert [rel for rel, row in rows.items() if row.state == "orphan"] == []
        assert rows["commands/a.md"].state == "missing" and rows["commands/b.md"].state == "missing"

        twin = _make_dir_link(outside, live / "whole")  # live is a link at the same place
        try:
            rows = {r.rel: r for r in report(root, live, ["whole"])}
            assert rows == {"whole": DiffRow("whole", *expected)}
        finally:
            _remove(twin)

        # an entry that is a link to a file, where the host can make one: not compared either
        note = root / "notes.md"
        try:
            os.symlink(outside / "precious.txt", note)
        except (OSError, NotImplementedError):
            return  # no privilege for file symlinks here; the directory links above needed none
        try:
            rows = {r.rel: r for r in report(root, live, ["notes.md"])}
            assert rows == {"notes.md": DiffRow(
                "notes.md", "differs", "build is a symlink: what it points at is not compared")}
        finally:
            os.unlink(note)
    finally:
        for link in made:
            _remove(link)


def test_d14_a_directory_in_the_build_tree_that_cannot_be_read_is_reported(tmp_path, monkeypatch):
    """读不了的目录（权限、没挂上的盘）`os.walk` 默认跳过：build 树里的这一段 diff 从前什么都不说，live 里它下面的
    文件被当成 orphan。现在这一段按 differs 报出来，它下面的 live 不评；其余照常比。"""
    import os

    root, live = build(tmp_path)
    for name in ("a.md", "b.md"):
        (live / "commands" / name).write_text(name.split(".")[0] + "\n", encoding="utf-8")
    for tree in (root, live):
        (tree / "commands" / "locked" / "deep").mkdir(parents=True)
        (tree / "commands" / "locked" / "deep" / "hidden.md").write_text("hidden\n", encoding="utf-8")
    real, denied = os.scandir, os.path.normcase(str(root / "commands" / "locked"))

    def scandir(path="."):
        if os.path.normcase(os.path.abspath(os.fspath(path))) == denied:
            raise PermissionError(13, "Access is denied", os.fspath(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", scandir)
    rows = {r.rel: (r.state, r.detail) for r in report(root, live, ["commands"])}
    assert rows["commands/locked"] == (
        "differs", "build: a directory that cannot be read — what it holds is not compared"), rows
    assert not any(rel.startswith("commands/locked/") for rel in rows), sorted(rows)
    assert [rel for rel, (state, _) in rows.items() if state == "orphan"] == []
    assert rows["commands/a.md"] == ("same", "") and rows["commands/b.md"] == ("same", "")
