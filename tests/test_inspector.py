"""M5 契约测试 — `harness.inspector`（观测层：live 事实 → Observed）。

契约（对应 docs/specs/harness-class-model.md 的 StatusInspector + Observed）：

S1 目标不存在 → `exists=False`，其余字段保持"无信息"，不猜测。
S2 符号链接 → `is_link=True`，`link_target` **原样返回**（含 Windows 扩展前缀），本层不做归一化。
S3 目录 junction → 也算 `is_link=True`（`is_symlink()` 为 False 的真实陷阱）。
S4 普通副本 → `is_link=False`，`file_hash` 为实测 sha256（与记录值可比）。
S5 `managed` 只取决于 ledger 里有没有这条记录，与本层无关。
S6 目录目标：`foreign_entries` = 实际子项 − 期望子项，**排序稳定**且可复现。
S7 `skipped` 由调用方传入（设备级跳过），本层不推断。
S8 纯读：整个 `inspect()` 不产生任何写操作（FakeFS 记录所有调用）。
S9 同一输入两次调用结果相等（不可变性 + 确定性）。
S10 真实文件系统冒烟：tmp 目录里的普通文件能算出 hash、不存在路径能判为 absent。
S11 `is_junction` 只定义一次，按 reparse tag 判断：与 3.12 的原生判定一致，3.11 上同样成立；`LocalFS` 看得见悬空的 junction。
S12 `list_tree` 是唯一的遍历：链接按自己的路径报出来，它指向的东西一个都不列——文件、悬空的、根本身是链接，都一样。
S13 读不了的目录：`os.walk` 默认跳过；`strict` 时把那个 OSError 抛出来——要往树里写的调用方不能把"没看见"当成"没有"；
C   只做汇报的调用方给一个 `errors` 列表，逐个收到这些错误，遍历照常走完。
"""

import hashlib
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.inspector import LocalFS, StatusInspector  # noqa: E402
from harness.planner import Observed, Target  # noqa: E402

CMD = Target(agent="opencode", kind="command", src="build/opencode/commands/x.md",
             dest="C:/live/commands/x.md", mode="link", axis="content")
COPY = Target(agent="opencode", kind="setting", src="state/rendered/x.json",
              dest="C:/live/x.json", mode="copy", axis="settings")
DIRLINK = Target(agent="claude", kind="skill", src="canonical/skills/x",
                 dest="C:/live/skills/x", mode="link", axis="content")


class FakeFS:
    """确定性替身：所有路径→事实都是字面量，且记录调用（用于证明"只读"）。"""

    def __init__(self, nodes, children=None):
        self.nodes = nodes          # path -> dict(exists, kind, target, hash)
        self.children = children or {}  # path -> tuple(entries)
        self.calls = []

    def exists(self, path):
        self.calls.append(("exists", path))
        return bool(self.nodes.get(path, {}).get("exists"))

    def link_kind(self, path):
        self.calls.append(("link_kind", path))
        return self.nodes.get(path, {}).get("kind", "none")

    def link_target(self, path):
        self.calls.append(("link_target", path))
        return self.nodes.get(path, {}).get("target")

    def file_hash(self, path):
        self.calls.append(("file_hash", path))
        return self.nodes.get(path, {}).get("hash")

    def entries(self, path):
        self.calls.append(("entries", path))
        return self.children.get(path)

    def write_any(self, *a, **k):  # pragma: no cover - 只是让"写"这个方法存在以便断言没被用
        self.calls.append(("write", a))


def inspect(target, fs, **kw):
    return StatusInspector(fs).inspect(target, **kw)


def test_s1_absent_target_has_no_invented_facts():
    o = inspect(CMD, FakeFS({}))
    assert o.exists is False and o.is_link is False and o.managed is False


def test_s2_symlink_target_is_reported_verbatim():
    raw = "\\\\?\\C:\\Users\\alice\\github\\weeform\\agent-harness\\build\\AGENTS.md"
    fs = FakeFS({CMD.dest: {"exists": True, "kind": "symlink", "target": raw}})
    o = inspect(CMD, fs, record={"kind": "link", "impl": "symlink", "target": "x"})
    assert o.is_link is True
    assert o.link_target == raw, "inspector 只报告事实；归一化是 planner 的职责"
    assert o.managed is True


def test_s3_directory_junction_counts_as_a_link():
    fs = FakeFS({DIRLINK.dest: {"exists": True, "kind": "junction", "target": "C:/canonical/skills/x"}})
    o = inspect(DIRLINK, fs)
    assert o.is_link is True and o.link_target == "C:/canonical/skills/x"


def test_s4_copy_reports_a_real_hash():
    fs = FakeFS({COPY.dest: {"exists": True, "kind": "none", "hash": "abc123"}})
    o = inspect(COPY, fs, record={"kind": "copy", "sha": "abc123"}, desired_hash="abc123")
    assert (o.is_link, o.desired_hash, o.recorded_hash) == (False, "abc123", "abc123")


def test_s5_managed_comes_only_from_the_ledger():
    fs = FakeFS({CMD.dest: {"exists": True, "kind": "symlink", "target": CMD.src}})
    assert inspect(CMD, fs).managed is False
    assert inspect(CMD, fs, record={"kind": "link"}).managed is True


def test_s6_foreign_entries_are_sorted_and_reproducible():
    fs = FakeFS({DIRLINK.dest: {"exists": True, "kind": "none"}},
                children={DIRLINK.dest: ("zeta", "company-git", "alpha")})
    o1 = inspect(DIRLINK, fs, expected_children=("company-git",))
    o2 = inspect(DIRLINK, fs, expected_children=("company-git",))
    assert o1.foreign_entries == ("alpha", "zeta") == o2.foreign_entries


def test_s7_skipped_is_passed_through_not_inferred():
    fs = FakeFS({})
    assert inspect(COPY, fs, skipped=True).skipped is True
    assert inspect(COPY, fs).skipped is False


def test_s8_inspection_never_writes():
    fs = FakeFS({CMD.dest: {"exists": True, "kind": "symlink", "target": CMD.src}})
    inspect(CMD, fs, record={"kind": "link"})
    assert all(call[0] != "write" for call in fs.calls)


def test_s9_same_input_same_result():
    fs = FakeFS({CMD.dest: {"exists": True, "kind": "symlink", "target": CMD.src}})
    assert inspect(CMD, fs, record={"kind": "link"}) == inspect(CMD, fs, record={"kind": "link"})


def test_s10_real_filesystem_smoke(tmp_path):
    f = tmp_path / "x.json"
    f.write_text('{"a": 1}\n', encoding="utf-8")
    target = Target(agent="opencode", kind="setting", src=str(f), dest=str(f), mode="copy", axis="settings")
    o = inspect(target, LocalFS(), record={"kind": "copy", "sha": "ignored"})
    assert o.exists is True and o.is_link is False
    assert o.recorded_hash == "ignored"
    assert hashlib.sha256(f.read_bytes()).hexdigest() == LocalFS().file_hash(str(f))
    absent = Target(agent="x", kind="setting", src="s", dest=str(tmp_path / "nope"), mode="copy", axis="settings")
    assert inspect(absent, LocalFS()).exists is False


def test_s11_is_junction_is_the_reparse_tag_whatever_the_python(tmp_path):
    """S3 的判定只定义一次（`inspector.is_junction`），executor、diff 与 CLI 也用它。`Path.is_junction`
    是 3.12 才有的，从前的 fallback 在 3.11 上把 junction 当成普通目录。这里用真实文件系统
    核对：与 3.12 的原生判定逐项相同，并且在每个版本上走的是同一条代码路径。"""
    import contextlib
    import os
    import shutil

    from harness.inspector import is_junction

    target = tmp_path / "target"
    target.mkdir()
    plain = tmp_path / "plain"
    plain.mkdir()
    file = tmp_path / "x.txt"
    file.write_text("x\n", encoding="utf-8")
    cases = {True: [], False: [plain, file, tmp_path / "missing"]}
    try:
        if sys.platform == "win32":
            import _winapi  # needs no privilege, unlike a symlink

            gone = tmp_path / "gone"
            gone.mkdir()
            for name in ("junction", "dangling"):
                existing = target if name == "junction" else gone
                _winapi.CreateJunction(str(existing), str(tmp_path / name))
                cases[True].append(tmp_path / name)
            shutil.rmtree(gone)  # leaves `dangling` pointing at nothing
        for name, src, kw in (("dir-link", target, {"target_is_directory": True}),
                              ("file-link", file, {})):
            try:
                os.symlink(str(src), str(tmp_path / name), **kw)
            except (OSError, NotImplementedError, AttributeError):
                continue  # no symlinks on this host; the junctions above needed no privilege
            cases[False].append(tmp_path / name)
        fs = LocalFS()  # a dangling junction still occupies its path
        for path in cases[True]:
            assert fs.exists(str(path)) is True, path
            assert fs.link_kind(str(path)) == "junction", path
            assert fs.link_target(str(path)), path
        for path in cases[False]:  # a symlink is a link of another kind, not a junction
            assert fs.link_kind(str(path)) != "junction", path
        for expected, paths in cases.items():
            for path in paths:
                assert is_junction(path) is expected, path
                native = getattr(path, "is_junction", None)  # Python 3.12+
                if native is not None:
                    assert native() is expected, path
    finally:
        for path in cases[True]:
            with contextlib.suppress(FileNotFoundError):
                os.rmdir(path)  # removes the junction, never what it points at


def test_s12_list_tree_names_a_link_and_lists_nothing_behind_it(tmp_path):
    """清理、指纹、目标清单、orphan 扫描用的都是同一个遍历（`walk_tree`）：链接按它自己的路径报出来，
    它指向的东西一个都不列。顺着链接走下去，就是 build 的清理删掉外部文件的来路。"""
    import contextlib
    import os
    import shutil

    from harness.inspector import is_link, list_tree, walk_tree

    root = tmp_path / "tree"
    (root / "a").mkdir(parents=True)
    (root / "a" / "x.md").write_text("x\n", encoding="utf-8")
    (root / "b.md").write_text("b\n", encoding="utf-8")
    plain = sorted([root / "b.md", root / "a" / "x.md"])
    assert list_tree(root) == (plain, [])
    assert list_tree(tmp_path / "missing") == ([], [])

    outside = tmp_path / "outside"
    (outside / "deep").mkdir(parents=True)
    (outside / "precious.txt").write_text("keep\n", encoding="utf-8")
    (outside / "deep" / "nested.txt").write_text("keep\n", encoding="utf-8")
    gone = tmp_path / "gone"
    gone.mkdir()
    made = {}

    def remove(link):
        if os.path.islink(link):
            os.unlink(link)
        else:
            os.rmdir(link)

    try:
        if sys.platform == "win32":
            import _winapi  # needs no privilege, unlike a symlink

            for name, target in (("junction", outside), ("dangling", gone)):
                _winapi.CreateJunction(str(target), str(root / name))
                made[name] = root / name
        for name, target in (("dir-link", outside), ("file-link", outside / "precious.txt"),
                             ("gone-link", gone)):
            try:
                os.symlink(str(target), str(root / name),
                           **({"target_is_directory": True} if name == "dir-link" else {}))
            except (OSError, NotImplementedError):
                continue  # no symlinks on this host; the junctions above needed no privilege
            made[name] = root / name
        if not made:
            pytest.skip("this host can make no link")
        shutil.rmtree(gone)

        files, links = list_tree(root)
        assert files == plain, "nothing behind a link is a file of this tree"
        assert sorted(links) == sorted(made.values())
        assert all(is_link(path) for path in links), "live or dangling, a link is named as one"

        directory_link = made.get("junction", made.get("dir-link"))
        if directory_link is not None:
            # the root itself, when it is a link, is the only entry: the tree is not entered
            assert list_tree(directory_link) == ([], [directory_link])
            # and by the walk the prune uses directly: nothing of what the link leads to comes back
            assert list(walk_tree(directory_link)) == []
    finally:
        for link in made.values():
            with contextlib.suppress(OSError):
                remove(link)


def test_s13_a_directory_that_cannot_be_read_raises_when_the_caller_insists(tmp_path, monkeypatch):
    """`os.walk` 默认跳过读不了的目录，不吭声。要往树里写的调用方（build）不能把"没看见"当成"没有"：
    读不了的目录里可能正有一个链接。`strict` 把那个 OSError 原样抛出来；不 strict 时照旧跳过。"""
    import os

    from harness.inspector import list_tree

    root = tmp_path / "tree"
    (root / "open").mkdir(parents=True)
    (root / "open" / "x.md").write_text("x\n", encoding="utf-8")
    locked = root / "locked"
    (locked / "deep").mkdir(parents=True)
    (locked / "deep" / "hidden.md").write_text("hidden\n", encoding="utf-8")
    real, denied = os.scandir, os.path.normcase(str(locked))

    def scandir(path="."):
        if os.path.normcase(os.path.abspath(os.fspath(path))) == denied:
            raise PermissionError(13, "Access is denied", os.fspath(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", scandir)
    assert list_tree(root) == ([root / "open" / "x.md"], []), "not strict: passed over, as os.walk does"
    with pytest.raises(PermissionError):
        list_tree(root, strict=True)

    seen = []  # a caller that only reports: the walk goes on, and each unreadable directory is named
    assert list_tree(root, errors=seen) == ([root / "open" / "x.md"], [])
    assert [type(error) for error in seen] == [PermissionError]
    assert [os.path.normcase(error.filename) for error in seen] == [denied], seen
    assert list_tree(tmp_path / "missing", errors=seen) == ([], []) and len(seen) == 1, (
        "a root that is not there is not a directory that cannot be read")
