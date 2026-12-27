"""M3 契约测试 — `harness.planner`（部署判定层，纯函数，不碰磁盘）。

契约（对应 docs/specs/harness-class-model.md 的 DeploymentPlan / Deployer + R1 五状态表）：

P1 目标不存在（未接管-空）→ `deploy`。
P2 未接管但已有内容 → `ask`（**绝不** park / 覆盖 / 删除）。
P3 已接管 link，链接指向错误 → `relink`（不 commit，不重建内容）。
P4 已接管 link，链接正确且内容无漂移 → `noop`；源内容有漂移 → `commit`（部署动作不是提交）。
P5 已接管 copy，hash 不符 → `park-deploy`。
P6 已接管目录里出现外来条目（混合）→ `ask`，不批量处理。
P7 设备跳过该 settings 条目 → `noop`，理由为 `skipped by device`。
P8 幂等：把动作应用到状态上再判定，必须全为 `noop`（判定表与执行语义自洽）。
P9 纯函数：同输入两次得到相同计划；判定过程不读取任何文件系统。
P10 `os.readlink` 带回的 Windows 扩展前缀不算另一个目标：否则所有链接都会被误判为 `relink`。
"""

import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.planner import (  # noqa: E402
    Action,
    Observed,
    PlannerError,
    Target,
    plan,
    plan_all,
)

CMD = Target(agent="opencode", kind="command", src="build/opencode/commands/x.md",
             dest="C:/live/commands/x.md", mode="link", axis="content")


def obs(**kw):
    base = dict(exists=True, is_link=False, link_target=None, desired_hash="h1",
                recorded_hash="h1", managed=True, foreign_entries=(), skipped=False)
    base.update(kw)
    return Observed(**base)


def test_p1_absent_target_is_deployed():
    assert plan(CMD, obs(exists=False, managed=False)).kind == "deploy"


def test_p2_unmanaged_with_content_asks_and_never_destroys():
    a = plan(CMD, obs(managed=False))
    assert a.kind == "ask" and "never managed" in a.reason.lower()


def test_p3_managed_link_pointing_elsewhere_is_relinked():
    a = plan(CMD, obs(is_link=True, link_target="C:/somewhere/else.md"))
    assert a.kind == "relink" and a.reason


def test_p4_managed_link_is_noop_or_commit_only_for_source_drift():
    good = obs(is_link=True, link_target=CMD.src)
    assert plan(CMD, good).kind == "noop"
    assert plan(CMD, good, content_drift=True).kind == "commit"


def test_p5_managed_copy_with_hash_mismatch_is_parked_then_redeployed():
    copy = Target(agent="opencode", kind="setting", src="state/rendered/x.json",
                  dest="C:/live/x.json", mode="copy", axis="settings")
    a = plan(copy, obs(desired_hash="new", recorded_hash="old"))
    assert a.kind == "park-deploy"


def test_p6_foreign_entries_inside_a_managed_dir_ask():
    a = plan(CMD, obs(is_link=True, link_target=CMD.src, foreign_entries=("wide-preview",)))
    assert a.kind == "ask" and "mixed" in a.reason.lower()


def test_p7_device_skipped_settings_entry_is_a_noop_with_reason():
    copy = Target(agent="claude", kind="setting", src="state/rendered/s.json",
                  dest="C:/live/s.json", mode="copy", axis="settings")
    a = plan(copy, obs(skipped=True))
    assert a.kind == "noop" and "skipped by device" in a.reason


def test_p8_planning_is_idempotent_after_applying():
    """把动作应用到状态上，再判定一次，必须全是 noop（否则会出现 A→B→A 的往复）。"""

    def apply(target, state, action):
        if action.kind in ("deploy", "relink", "park-deploy"):
            return obs(exists=True, is_link=(target.mode == "link"),
                       link_target=target.src if target.mode == "link" else None,
                       desired_hash="h1", recorded_hash="h1")
        return state

    cases = [
        (CMD, obs(exists=False, managed=False)),
        (CMD, obs(is_link=True, link_target="C:/elsewhere")),
    ]
    for target, state in cases:
        a = plan(target, state)
        after = apply(target, state, a)
        assert plan(target, after).kind == "noop", (target.kind, a.kind)


def test_p9_plan_is_pure_and_deterministic(monkeypatch):
    def boom(*a, **k):  # 任何文件系统读取都会让测试失败
        raise AssertionError("planner must not touch the filesystem")

    for name in ("open", "stat", "exists"):
        monkeypatch.setattr("builtins.open", boom, raising=False)
    monkeypatch.setattr(Path, "exists", boom, raising=False)
    a1 = plan(CMD, obs(is_link=True, link_target=CMD.src))
    a2 = plan(CMD, obs(is_link=True, link_target=CMD.src))
    assert a1 == a2 == Action(kind="noop", target=CMD, reason="link already correct")


def test_p10_windows_extended_length_prefix_is_not_a_different_target():
    r"""真实故障（本机回放踩到）：os.readlink 返回 \\?\C:\...，字符串不等会让所有链接误判为 relink。"""
    extended = "\\\\?\\C:\\Users\\alice\\github\\weeform\\agent-harness\\build\\AGENTS.md"
    t = Target(agent="opencode", kind="entry", src="C:/Users/alice/github/weeform/agent-harness/build/AGENTS.md",
               dest="C:/Users/alice/.config/opencode/AGENTS.md", mode="link")
    assert plan(t, obs(is_link=True, link_target=extended)).kind == "noop"


def test_plan_all_preserves_input_order_and_summarises():
    targets = [CMD, Target(agent="opencode", kind="agent", src="s2", dest="d2", mode="link", axis="content")]
    actions = plan_all([(targets[0], obs(exists=False, managed=False)), (targets[1], obs(managed=False))])
    assert [a.kind for a in actions] == ["deploy", "ask"]
    assert [a.target.dest for a in actions] == ["C:/live/commands/x.md", "d2"]


def test_unknown_mode_is_an_error():
    with pytest.raises(PlannerError, match="mode"):
        Target(agent="x", kind="command", src="s", dest="d", mode="symlink-magic", axis="content")
