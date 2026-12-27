"""N1 契约测试 — deploy 的两道闸（与渲染无关的那部分）。

G1 `deploy` 必须点名 `--agent`（裸跑 exit 2，R3 契约）。
G2 有 pending 变更但没有 `--record` → 拒绝执行（ledger 会与实际状态脱节）。
G3 `--dry-run` 不许写盘。
G4 未受管的实体文件：`--park-unmanaged` 时先 park 再复制；dry-run 里同一组参数要把这次接管列进计划。
G5 `--dry-run` 与 `--apply` 互斥：同时出现时在任何规划之前拒绝（曾经按 --apply 执行）。
G6 带 `--park-unmanaged` 的 dry-run 把会接管的文件列为 `takeover` 并计入 would change，不再报 `ask`。
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.cli import Row, _deploy  # noqa: E402
from harness.ledger import Ledger  # noqa: E402
from harness.planner import Action, Target  # noqa: E402

CLI = [sys.executable, str(REPO / "bin/harness/cli.py")]


def test_g1_deploy_requires_an_agent():
    r = subprocess.run(CLI + ["deploy", "--apply"], capture_output=True, text=True)
    assert r.returncode == 2
    assert "agent" in (r.stdout + r.stderr).lower()


def test_g2_apply_with_pending_changes_requires_record(tmp_path):
    live = tmp_path / "live"  # `_deploy` looks for links on each destination's path: it needs the root
    t = Target(agent="opencode", kind="commands", src="s", dest=str(live / "d"), mode="copy")
    row = Row(target=t, observed=None, action=Action("deploy", t, "absent"))
    ledger = Ledger.load(tmp_path / "manifest.json")
    assert _deploy([row], ledger, REPO, apply=True, record=False, live_roots={"opencode": live}) == 2


def test_g3_dry_run_never_writes(tmp_path, monkeypatch):
    live = tmp_path / "live"
    t = Target(agent="opencode", kind="commands", src="s", dest=str(live / "d"), mode="copy")
    row = Row(target=t, observed=None, action=Action("deploy", t, "absent"))
    ledger = Ledger.load(tmp_path / "manifest.json")

    from harness import executor as executor_mod

    def boom(*a, **k):
        raise AssertionError("dry-run must not touch the filesystem")

    monkeypatch.setattr(executor_mod.Executor, "apply", boom)
    assert _deploy([row], ledger, REPO, apply=False, record=False, live_roots={"opencode": live}) == 0


def test_g4_park_unmanaged_takes_over_a_legacy_destination(tmp_path):
    """未接管的实体文件：--park-unmanaged 时先 park 再复制（不丢数据）。"""
    from harness.cli import Row as _Row
    from harness.inspector import LocalFS
    from harness.ledger import Ledger as _Ledger

    live = tmp_path / "live"; live.mkdir()
    dest = live / "x.md"; dest.write_text("legacy\n", encoding="utf-8")
    src = tmp_path / "build" / "x.md"; src.parent.mkdir(); src.write_text("new\n", encoding="utf-8")
    t = Target(agent="claude", kind="memory", src=str(src), dest=str(dest), mode="copy")
    obs = LocalFS()
    row = _Row(target=t, observed=None, action=Action("ask", t, "never managed"))

    # a takeover writes the destination too, so it needs --record just like a planned deploy
    ledger = _Ledger.load(tmp_path / "m.json")
    assert _deploy([row], ledger, tmp_path, apply=True, record=False,
                   park_unmanaged=True, live_roots={"claude": live}) == 2
    assert dest.read_text(encoding="utf-8") == "legacy\n", "a refusal must not touch the destination"

    rc = _deploy([row], ledger, tmp_path, apply=True, record=True,
                 park_unmanaged=True, live_roots={"claude": live})
    assert rc == 0
    assert dest.read_text(encoding="utf-8") == "new\n"
    parked = list((tmp_path / "state/parked").rglob("x.md"))
    assert parked and parked[0].read_text(encoding="utf-8") == "legacy\n"


def test_g5_dry_run_and_apply_exclude_each_other(monkeypatch, capsys):
    """两个 flag 同时出现时曾按 --apply 执行：存在性检查之后 `--dry-run` 就没再被读过。

    拒绝必须发生在任何规划之前 —— 所以把规划和环境写入都换成炸弹。
    """
    from harness import cli, device_env

    def boom(*a, **k):
        raise AssertionError("a conflicting invocation must be refused before any planning")

    monkeypatch.setattr(cli, "status_report", boom)
    monkeypatch.setattr(device_env, "sync_area", boom)
    rc = cli.main(["--repo", str(REPO), "deploy", "--agent", "opencode", "--dry-run", "--apply"])
    assert rc == 2
    assert "exclude each other" in capsys.readouterr().err


def test_g6_a_dry_run_shows_the_takeover_its_flags_will_make(tmp_path, capsys):
    """计划就是评审面：带 `--park-unmanaged` 的 dry-run 要把会接管的文件列为变更，而不是照旧报
    `ask`——否则预览和真正的 apply 对不上，README 的示例也无从让两者保持同一组参数。"""
    live = tmp_path / "live"
    live.mkdir()
    dest = live / "x.md"
    dest.write_text("legacy\n", encoding="utf-8")
    src = tmp_path / "build" / "x.md"
    src.parent.mkdir()
    src.write_text("new\n", encoding="utf-8")
    t = Target(agent="claude", kind="memory", src=str(src), dest=str(dest), mode="copy")
    row = Row(target=t, observed=None, action=Action("ask", t, "never managed"))
    ledger = Ledger.load(tmp_path / "m.json")

    assert _deploy([row], ledger, tmp_path, apply=False, live_roots={"claude": live}) == 0
    out = capsys.readouterr().out
    assert "! ask" in out and "would change: 0 | asked: 1" in out and "takeover" not in out

    assert _deploy([row], ledger, tmp_path, apply=False, park_unmanaged=True,
                   live_roots={"claude": live}) == 0
    out = capsys.readouterr().out
    assert "takeover" in out and str(dest) in out and "never managed" in out
    assert "would change: 1 | asked: 0" in out and "! ask" not in out
    assert dest.read_text(encoding="utf-8") == "legacy\n", "a dry run parks nothing"
