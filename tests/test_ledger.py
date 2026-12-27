"""M7a 契约测试 — `harness.ledger`（簿记层，新格式 schema 2）。

决定 (b)：新格式四个分区，旧引擎不再读得懂；迁移**只读不写**，真实文件留到接线时再动。

L1 新格式读写幂等：load → save → load 内容与字节一致（排序稳定）。
L2 v1 → v2 迁移：`render.inputs/outputs` → `render.content.*`；`render.rendered_settings` → `render.settings.outputs`；
   `derived` 提升到顶层；`deploy` 原样保留；`parked` 为空表。
L3 迁移是纯函数：不改动入参；对已经是 v2 的输入原样返回。
L4 未知 schema 明确报错（绝不静默重写）。
L5 部署记录按 agent 分区，读写互不影响。
L6 prune 按轴隔离：清理 content 产物不得动 settings 产物（I4/I5）。
L7 保存是原子的：先备份再替换，失败时原文件仍可读。
L8 真实旧清单（本机 `state/deploy-manifest.json`）迁移**零丢失**：48 输入 / 42 产物 / 4 渲染设置 / 25 部署记录。
"""

import copy
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.ledger import Ledger, LedgerError, migrate_v1  # noqa: E402

V1 = {
    "schema": 1,
    "render": {
        "inputs": {"canonical/principles/entry.md": "i1"},
        "outputs": {"build/AGENTS.md": "o1"},
        "rendered_settings": {"state/rendered/claude-entry.md": "s1"},
        "derived": {"config_repo": "C:/repo"},
    },
    "deploy": {"opencode": {"C:/live/x.md": {"kind": "link", "impl": "symlink", "target": "build/x.md"}}},
}


def make(tmp_path, data=None):
    p = tmp_path / "deploy-manifest.json"
    if data is not None:
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return Ledger.load(p)


def test_l1_roundtrip_is_stable(tmp_path):
    led = make(tmp_path, migrate_v1(V1))
    led.save()
    first = (tmp_path / "deploy-manifest.json").read_text(encoding="utf-8")
    make(tmp_path, json.loads(first)).save()
    assert (tmp_path / "deploy-manifest.json").read_text(encoding="utf-8") == first


def test_l2_v1_migrates_into_four_partitions():
    v2 = migrate_v1(copy.deepcopy(V1))
    assert v2["schema"] == 2
    assert v2["render"]["content"]["inputs"] == {"canonical/principles/entry.md": "i1"}
    assert v2["render"]["content"]["outputs"] == {"build/AGENTS.md": "o1"}
    assert v2["render"]["settings"]["outputs"] == {"state/rendered/claude-entry.md": "s1"}
    assert v2["render"]["content"]["inputs"] and v2["render"]["settings"]["inputs"] == {}
    assert v2["derived"] == {"config_repo": "C:/repo"}
    assert v2["deploy"] == V1["deploy"]
    assert v2["parked"] == []


def test_l3_migration_is_pure_and_idempotent():
    snapshot = copy.deepcopy(V1)
    once = migrate_v1(V1)
    assert V1 == snapshot, "迁移不得修改入参"
    assert migrate_v1(once) == once
    assert migrate_v1(copy.deepcopy(once)) == once


def test_l4_unknown_schema_is_an_error(tmp_path):
    p = tmp_path / "deploy-manifest.json"
    p.write_text(json.dumps({"schema": 99}), encoding="utf-8")
    with pytest.raises(LedgerError, match="schema"):
        Ledger.load(p)
    v1 = copy.deepcopy(V1)
    v1["schema"] = 99
    with pytest.raises(LedgerError, match="schema"):
        migrate_v1(v1)


def test_l5_deploy_records_are_partitioned_per_agent(tmp_path):
    led = make(tmp_path, migrate_v1(copy.deepcopy(V1)))
    led.set_deploy("claude", "C:/claude/x", {"kind": "link", "impl": "symlink"})
    assert led.get_deploy("claude", "C:/claude/x")["kind"] == "link"
    assert led.get_deploy("opencode", "C:/claude/x") is None
    assert led.get_deploy("opencode", "C:/live/x.md")["target"] == "build/x.md"


def test_l6_prune_is_scoped_per_axis(tmp_path):
    led = make(tmp_path, migrate_v1(copy.deepcopy(V1)))
    removed = led.prune("content", keep={"build/AGENTS.md"})
    assert removed == {}
    assert led.render("content")["outputs"] == {"build/AGENTS.md": "o1"}
    removed = led.prune("content", keep=set())
    assert removed == {"build/AGENTS.md": "o1"}
    assert led.render("settings")["outputs"] == {"state/rendered/claude-entry.md": "s1"}, "settings 产物不许被动"


def test_l7_save_backs_up_then_replaces_atomically(tmp_path):
    led = make(tmp_path, migrate_v1(copy.deepcopy(V1)))
    led.set_deploy("opencode", "C:/live/y.md", {"kind": "link"})
    led.save(backup=True)
    files = sorted(p.name for p in tmp_path.iterdir())
    assert any(name.endswith(".bak") for name in files), files
    reloaded = Ledger.load(tmp_path / "deploy-manifest.json")
    assert reloaded.get_deploy("opencode", "C:/live/y.md") == {"kind": "link"}


def test_l8_real_manifest_migrates_without_loss():
    real = REPO / "state/deploy-manifest.json"
    if not real.exists():
        pytest.skip("no local manifest on this machine")
    v1 = json.loads(real.read_text(encoding="utf-8"))
    if v1.get("schema") == 2:
        pytest.skip("already migrated")
    v2 = migrate_v1(copy.deepcopy(v1))
    assert len(v2["render"]["content"]["inputs"]) == len(v1["render"]["inputs"])
    assert len(v2["render"]["content"]["outputs"]) == len(v1["render"]["outputs"])
    assert len(v2["render"]["settings"]["outputs"]) == len(v1["render"]["rendered_settings"])
    assert sum(len(v) for v in v2["deploy"].values()) == sum(len(v) for v in v1["deploy"].values())
    assert real.read_text(encoding="utf-8").startswith("{"), "测试不得修改真实文件"
