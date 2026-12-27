"""M6 契约测试 — `harness.executor`（执行层：**唯一**会写 live 目录的地方）。

契约：
E1 `noop` / `commit` 不产生任何写操作（提交是人的事，不是部署器的事）。
E2 `ask` → 拒绝执行，目标内容与 mtime 均不变（绝不 park、绝不覆盖、绝不删除）。
E3 `deploy`（link）建链接；随后 M5→M3 判定必须为 `noop`。
E4 `relink` 把错误链接替换成正确链接。
E5 `park-deploy` 先把旧内容**移动**到 park 目录（内容仍可读），再部署新内容。
E6 幂等：apply 之后 inspect+plan 必须全 `noop`（与 M3 的 P8 对齐）。
E7 缺失的父目录会被创建。
E8 `deploy`（copy）落地后 hash 与源一致；再次 apply 为 `noop`。
E9 park 路径不会相撞：basename 相同、目录不同的目的地各留一份。
E10 同一个目的地 park 两次，两份都留下。
E11 替换失败时不留临时文件，旧文件保持完好。
E12 落地内容与源不一致 → 报错，不算部署成功。
E13 junction 算链接：悬空时 `exists()` 仍为 True，`remove_link()` 只删链接、不动目标。
E14 park 一个 junction 时移走的是链接本身，`os.replace` 拒绝时也一样：不退化成拷贝它指向的目录。
E15 指向网络路径的 junction 跨卷时做不出能解析的新链接：直接拒绝，原链接原地不动。
"""

import hashlib
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.executor import ApplyResult, Executor, LocalDeviceFS  # noqa: E402
from harness.inspector import LocalFS, StatusInspector  # noqa: E402
from harness.planner import Action, Observed, Target, plan  # noqa: E402

STAMP = "20261102-120000"


def target(dest, src, mode="link", kind="command", axis="content"):
    return Target(agent="opencode", kind=kind, src=str(src), dest=str(dest), mode=mode, axis=axis)


def run(tmp_path, action, **fs_kw):
    ex = Executor(LocalDeviceFS(), park_root=str(tmp_path / "parked"), stamp=STAMP, **fs_kw)
    return ex.apply(action)


# --------------------------------------------------------------------------- #


def test_e1_noop_and_commit_write_nothing(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("x\n", encoding="utf-8")
    dest = tmp_path / "live" / "x.md"
    t = target(dest, src)
    for kind in ("noop", "commit"):
        r = run(tmp_path, Action(kind, t, "reason"))
        assert r.status == "noop"
        assert r.changed == ()
        assert not dest.exists()


def test_e2_ask_refuses_and_leaves_the_target_untouched(tmp_path):
    dest = tmp_path / "legacy" / "memory"
    dest.mkdir(parents=True)
    (dest / "identity.md").write_text("hand written\n", encoding="utf-8")
    before = (dest / "identity.md").stat().st_mtime_ns
    r = run(tmp_path, Action("ask", target(dest, tmp_path / "src"), "unmanaged"))
    assert r.status == "refused"
    assert (dest / "identity.md").read_text(encoding="utf-8") == "hand written\n"
    assert (dest / "identity.md").stat().st_mtime_ns == before
    assert not (tmp_path / "parked").exists()


def test_e3_deploy_link_then_status_is_noop(tmp_path):
    src = tmp_path / "build" / "x.md"
    src.parent.mkdir()
    src.write_text("body\n", encoding="utf-8")
    dest = tmp_path / "live" / "x.md"
    t = target(dest, src)
    r = run(tmp_path, Action("deploy", t))
    assert r.status == "applied" and r.changed == (str(dest),)
    assert dest.is_symlink() or LocalFS().link_kind(str(dest)) != "none"
    obs = StatusInspector(LocalFS()).inspect(t, record={"kind": "link"})
    assert plan(t, obs).kind == "noop"


def test_e4_relink_replaces_a_wrong_link(tmp_path):
    good = tmp_path / "build" / "good.md"
    bad = tmp_path / "build" / "bad.md"
    good.parent.mkdir()
    good.write_text("good\n", encoding="utf-8")
    bad.write_text("bad\n", encoding="utf-8")
    dest = tmp_path / "live" / "x.md"
    dest.parent.mkdir()
    dest.symlink_to(bad)
    t = target(dest, good)
    r = run(tmp_path, Action("relink", t))
    assert r.status == "applied"
    assert Path(dest).resolve() == good.resolve()


def test_e5_park_deploy_moves_old_content_aside(tmp_path):
    src = tmp_path / "state" / "rendered" / "settings.json"
    src.parent.mkdir(parents=True)
    src.write_text('{"new": true}\n', encoding="utf-8")
    dest = tmp_path / "live" / "settings.json"
    dest.parent.mkdir()
    dest.write_text('{"old": true}\n', encoding="utf-8")
    t = target(dest, src, mode="copy", kind="setting", axis="settings")
    r = run(tmp_path, Action("park-deploy", t))
    assert r.status == "applied" and r.parked_to
    assert Path(r.parked_to).read_text(encoding="utf-8") == '{"old": true}\n', "旧内容必须还在"
    assert dest.read_text(encoding="utf-8") == '{"new": true}\n'
    assert str(dest) in r.changed


def test_e6_apply_then_plan_is_idempotent(tmp_path):
    src = tmp_path / "build" / "x.md"
    src.parent.mkdir()
    src.write_text("body\n", encoding="utf-8")
    dest = tmp_path / "live" / "x.md"
    t = target(dest, src)
    run(tmp_path, Action("deploy", t))
    obs = StatusInspector(LocalFS()).inspect(t, record={"kind": "link"})
    again = plan(t, obs)
    assert again.kind == "noop"
    r2 = run(tmp_path, again)
    assert r2.status == "noop" and r2.changed == ()


def test_e7_missing_parent_directories_are_created(tmp_path):
    src = tmp_path / "src.md"
    src.write_text("x\n", encoding="utf-8")
    dest = tmp_path / "deep" / "a" / "b" / "x.md"
    run(tmp_path, Action("deploy", target(dest, src)))
    assert dest.exists()


def test_e8_copy_lands_with_matching_hash_and_is_then_noop(tmp_path):
    src = tmp_path / "state" / "rendered" / "s.json"
    src.parent.mkdir(parents=True)
    src.write_text('{"a": 1}\n', encoding="utf-8")
    dest = tmp_path / "live" / "s.json"
    t = target(dest, src, mode="copy", kind="setting", axis="settings")
    r = run(tmp_path, Action("deploy", t))
    assert r.status == "applied"
    assert hashlib.sha256(dest.read_bytes()).hexdigest() == hashlib.sha256(src.read_bytes()).hexdigest()
    obs = StatusInspector(LocalFS()).inspect(
        t, record={"kind": "copy", "sha": LocalFS().file_hash(str(src))}, desired_hash=LocalFS().file_hash(str(src))
    )
    assert plan(t, obs).kind == "noop"


def test_e9_park_paths_never_collide_on_a_shared_basename(tmp_path):
    """十个 skill 都有 SKILL.md：旧方案按 basename 落盘，第二个会覆盖第一个备份。"""
    ex = Executor(LocalDeviceFS(), park_root=str(tmp_path / "parked"), stamp=STAMP)
    first = tmp_path / "live" / "skills/log/SKILL.md"
    second = tmp_path / "live" / "skills/todo/SKILL.md"
    for path, text in ((first, "log\n"), (second, "todo\n")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    a = ex.park(str(first))
    b = ex.park(str(second))

    assert a != b, "两个同名文件必须落在不同的备份路径"
    assert Path(a).read_text(encoding="utf-8") == "log\n"
    assert Path(b).read_text(encoding="utf-8") == "todo\n"


def test_e10_parking_the_same_destination_twice_keeps_both_copies(tmp_path):
    ex = Executor(LocalDeviceFS(), park_root=str(tmp_path / "parked"), stamp=STAMP)
    dest = tmp_path / "live" / "x.md"
    dest.parent.mkdir(parents=True)
    dest.write_text("v1\n", encoding="utf-8")
    first = ex.park(str(dest))
    dest.write_text("v2\n", encoding="utf-8")
    second = ex.park(str(dest))

    assert first != second
    assert Path(first).read_text(encoding="utf-8") == "v1\n"
    assert Path(second).read_text(encoding="utf-8") == "v2\n"


def test_e11_a_failed_replace_leaves_no_temp_file(tmp_path, monkeypatch):
    src = tmp_path / "build" / "s.json"
    src.parent.mkdir()
    src.write_text('{"a": 1}\n', encoding="utf-8")
    dest = tmp_path / "live" / "s.json"
    dest.parent.mkdir()

    # happy path: the returned digest is the source's
    assert LocalDeviceFS().copy_file(str(dest), str(src)) == hashlib.sha256(src.read_bytes()).hexdigest()

    # a failing replace must abort the deploy and leave no temp file behind (the old file stays)
    from harness import executor as executor_mod

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(executor_mod.os, "replace", boom)
    with pytest.raises(OSError):
        LocalDeviceFS().copy_file(str(dest), str(src))
    assert not list(dest.parent.glob("*.tmp")), "失败后不得残留临时文件"
    assert dest.read_text(encoding="utf-8") == '{"a": 1}\n', "旧文件必须保持完好"


def test_e12_a_corrupted_copy_is_an_error_not_a_deploy(tmp_path):
    src = tmp_path / "build" / "s.json"
    src.parent.mkdir()
    src.write_text('{"a": 1}\n', encoding="utf-8")
    dest = tmp_path / "live" / "s.json"

    class LyingFS(LocalDeviceFS):
        """Writes the file but reports success — simulates a copy that lost bytes."""

        def copy_file(self, dest: str, src: str) -> str:
            Path(dest).write_bytes(b'{"a": ')
            return hashlib.sha256(Path(src).read_bytes()).hexdigest()

    ex = Executor(LyingFS(), park_root=str(tmp_path / "parked"), stamp=STAMP)
    with pytest.raises(Exception) as exc:
        ex.apply(Action("deploy", target(dest, src, mode="copy")))
    assert "did not land intact" in str(exc.value)


def test_e13_a_junction_is_seen_and_removed_as_a_link(tmp_path):
    """`is_symlink()` 对 junction 为 False，`exists()` 对悬空的 junction 为 False：看不见它，计划就会把这个
    路径当成空的。删掉 junction 时，目标目录的内容必须原样留下。"""
    if sys.platform != "win32":
        pytest.skip("directory junctions exist on Windows only")
    import contextlib
    import os
    import shutil

    import _winapi

    target = tmp_path / "target"
    target.mkdir()
    (target / "x.md").write_text("keep\n", encoding="utf-8")
    gone = tmp_path / "gone"
    gone.mkdir()
    junction, dangling = tmp_path / "junction", tmp_path / "dangling"
    links = []
    try:
        for existing, link in ((target, junction), (gone, dangling)):
            try:
                _winapi.CreateJunction(str(existing), str(link))
            except OSError as exc:
                pytest.skip(f"this host cannot create a junction: {exc}")
            links.append(link)
        shutil.rmtree(gone)  # leaves `dangling` pointing at nothing

        fs = LocalDeviceFS()
        occupied = fs.exists(str(junction)) and fs.exists(str(dangling))
        assert occupied, "a dangling junction still occupies its path"
        assert fs.is_dir(str(junction)) and not fs.is_dir(str(dangling))
        fs.remove_link(str(junction))
        fs.remove_link(str(dangling))
        assert not junction.exists() and not dangling.exists()
        kept = (target / "x.md").read_text(encoding="utf-8")
        assert kept == "keep\n", "removing a junction removes the link only"
    finally:
        for link in links:  # a failed assertion must not leave a junction behind
            with contextlib.suppress(FileNotFoundError):
                os.rmdir(link)


def test_e14_a_junction_is_moved_as_a_junction_where_replace_refuses(tmp_path, monkeypatch):
    """跨卷时 `os.replace` 会失败，`shutil.move` 的回退会把 junction 指向的目录整份拷贝走。park 一个
    junction 时移走的必须还是那个链接：它指向的目录留在原地，park 区里的东西仍然指回它。"""
    if sys.platform != "win32":
        pytest.skip("directory junctions exist on Windows only")
    import contextlib
    import os

    import _winapi

    from harness import executor as executor_mod
    from harness.inspector import is_junction

    target = tmp_path / "target"
    target.mkdir()
    (target / "precious.txt").write_text("precious\n", encoding="utf-8")
    link = tmp_path / "live" / "skills"
    link.parent.mkdir()
    parked = tmp_path / "parked" / "skills"
    try:
        _winapi.CreateJunction(str(target), str(link))

        def refuses(*args, **kwargs):
            raise OSError("what a move across volumes looks like")

        # both refuse across volumes, and `shutil.move` falls back to its own `os.rename`
        monkeypatch.setattr(executor_mod.os, "replace", refuses)
        monkeypatch.setattr(executor_mod.os, "rename", refuses)
        LocalDeviceFS().move(str(link), str(parked))
        assert is_junction(parked) and not link.exists()
        assert os.path.realpath(parked) == os.path.realpath(target), "the parked link leads to the same place"
        assert sorted(path.name for path in target.iterdir()) == ["precious.txt"]
    finally:
        for path in (parked, link):
            with contextlib.suppress(OSError):
                if is_junction(path):
                    os.rmdir(path)


def test_e15_a_junction_to_a_network_path_is_left_where_it_is_across_volumes(tmp_path, monkeypatch):
    """`CreateJunction` 把目标原样接在 `\\??\\` 后面，网络路径这样存下来的 junction 解析不了。跨卷 park 一个
    指向网络路径的 junction，park 区里会是一个死链接，live 里那个却已经被删了。所以直接拒绝，链接原地不动。
    本机没有网络共享可测：readlink 的回答是模拟的，`CreateJunction` 对网络路径的存法只读过源码、没有跑过。"""
    if sys.platform != "win32":
        pytest.skip("directory junctions exist on Windows only")
    import contextlib
    import os

    import _winapi

    from harness.executor import ExecutorError, LocalDeviceFS, _as_given
    from harness.executor import os as executor_os
    from harness.inspector import is_junction

    assert _as_given("\\\\?\\C:\\a\\b") == "C:\\a\\b", "the prefix goes, the path stays"
    assert _as_given("C:\\a\\b") == "C:\\a\\b" and _as_given("\\\\?\\C:\\") == "C:\\"
    for network in ("\\\\?\\UNC\\server\\share\\dir", "\\\\server\\share\\dir"):
        with pytest.raises(ExecutorError, match="network path"):
            _as_given(network)

    target = tmp_path / "target"
    target.mkdir()
    (target / "precious.txt").write_text("precious\n", encoding="utf-8")
    link = tmp_path / "live" / "skills"
    link.parent.mkdir()
    parked = tmp_path / "parked" / "skills"
    try:
        _winapi.CreateJunction(str(target), str(link))

        def refuses(*args, **kwargs):
            raise OSError("what a move across volumes looks like")

        monkeypatch.setattr(executor_os, "replace", refuses)
        monkeypatch.setattr(executor_os, "rename", refuses)
        monkeypatch.setattr(executor_os, "readlink", lambda path: "\\\\?\\UNC\\server\\share\\dir")
        with pytest.raises(ExecutorError, match="network path"):
            LocalDeviceFS().move(str(link), str(parked))
        assert is_junction(link) and not is_junction(parked), "the old link stays, no dead one is made"
        assert os.path.samefile(link, target) and (target / "precious.txt").exists()
    finally:
        with contextlib.suppress(OSError):
            os.rmdir(link)
