"""M1 契约测试 — `harness.document`（内容解析层）。

契约（对应 docs/specs/harness-class-model.md 的 Document / Section / SlotDecl / InlineNode）：

C1 无损：`parse_document(text).to_text() == text`，对 12 个真实文件（entry + 11 个 Tier-1 模块）全部成立。
C2 切分 fence-aware：围栏代码块内的 `#` 行不是标题。
C3 Section.id：标题派生 slug；`{#id}` 或紧随的 `<!-- section:id -->` 覆盖；重复 id 报错。
C4 SlotDecl：frontmatter `slots:` 解析为声明；未知 kind 报错。
C5 段落内方言：`<!-- agent:x -->` 解析为 Conditional（两支都保留，取舍在渲染期）；嵌套/未闭合/多余闭合/近似标记一律报错。
C6 SlotRef：`/user:<id>` 解析为 command_ref 槽位引用，**围栏内也要识别**（现状 `render_command_refs` 就是全量投影）。
C7 严格模式：声明了 `slots:` 时，未声明的槽位引用报错；未声明时不启用（兼容现状）。
"""

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.document import (  # noqa: E402
    Conditional,
    DocumentError,
    Fence,
    SlotRef,
    parse_document,
)

ENTRY = REPO / "canonical/principles/entry.md"
MEM_DIR = REPO / "canonical/principles/memory"


def _tier1_names():
    from harness.renderer import load_tier1

    return load_tier1(REPO)


def test_c1_roundtrip_is_lossless_on_real_files():
    files = [ENTRY] + [MEM_DIR / f"{n}.md" for n in _tier1_names()]
    assert len(files) == 12
    for p in files:
        text = p.read_text(encoding="utf-8")
        doc = parse_document(text, path=str(p))
        assert doc.to_text() == text, f"round-trip lost content: {p.name}"


def test_c2_headings_inside_fences_do_not_split_sections():
    text = "# A\n\n```bash\n# not a heading\n## neither\n```\n\n## B\n"
    doc = parse_document(text)
    assert [s.id for s in doc.sections] == ["a", "b"]
    assert "# not a heading" in doc.sections[0].to_text()


def test_c3_section_id_rules():
    text = "# Title One\n\nbody\n\n## Explicit {#custom-id}\n\nx\n\n### Anchored\n<!-- section:anchored-id -->\n\ny\n"
    doc = parse_document(text)
    assert [s.id for s in doc.sections] == ["title-one", "custom-id", "anchored-id"]


def test_c3_duplicate_section_ids_are_an_error():
    with pytest.raises(DocumentError, match="duplicate section id"):
        parse_document("# Same\n\na\n\n# Same\n\nb\n")


def test_c3_non_ascii_headings_fall_back_to_positional_ids():
    # 中文标题派生不出 slug（仓库里 overnight command 就是这种）→ 位置兜底，且不互相冲突
    doc = parse_document("# 中文标题\n\na\n\n## 另一个中文\n\nb\n")
    assert [s.id for s in doc.sections] == ["section-1", "section-2"]
    assert doc.to_text() == "# 中文标题\n\na\n\n## 另一个中文\n\nb\n"


def test_c4_slot_declarations_parse_from_frontmatter():
    text = "---\ndescription: d\nslots:\n  command_ref: {kind: function}\n  project_name: {kind: scalar, required: true}\n---\n\nbody\n"
    doc = parse_document(text)
    kinds = {s.name: (s.kind, s.required) for s in doc.slots}
    assert kinds == {"command_ref": ("function", False), "project_name": ("scalar", True)}


def test_c4_unknown_slot_kind_is_an_error():
    text = "---\nslots:\n  x: {kind: magic}\n---\n\nbody\n"
    with pytest.raises(DocumentError, match="unknown slot kind"):
        parse_document(text)


def test_c5_conditional_blocks_keep_both_branches_at_parse_time():
    text = "# A\n\n<!-- agent:claude -->\nclaude only\n<!-- /agent -->\n\n<!-- agent:opencode -->\nopencode only\n<!-- /agent -->\n"
    doc = parse_document(text)
    conds = [n for n in doc.iter_nodes() if isinstance(n, Conditional)]
    assert [sorted(n.agents) for n in conds] == [["claude"], ["opencode"]]


@pytest.mark.parametrize(
    "text, match",
    [
        ("<!-- agent:claude -->\n<!-- agent:opencode -->\n<!-- /agent -->\n<!-- /agent -->\n", "nested"),
        ("<!-- /agent -->\n", "without opening"),
        ("<!-- agent:claude -->\nno close\n", "unclosed"),
        ("<!-- agent: claude -->\nx\n<!-- /agent -->\n", "near-miss"),
    ],
)
def test_c5_malformed_markers_are_errors(text, match):
    with pytest.raises(DocumentError, match=match):
        parse_document(text)


def test_c6_command_refs_are_found_inside_fences_too():
    text = "# A\n\nuse /user:check-context here\n\n```bash\n# /user:handoff in a fence\n```\n"
    doc = parse_document(text)
    refs = [n for n in doc.iter_nodes() if isinstance(n, SlotRef)]
    assert [r.value for r in refs] == ["user:check-context", "user:handoff"]
    # 围栏必须仍然是 Fence 节点，而不是被拍平
    assert any(isinstance(n, Fence) for n in doc.iter_nodes())


def test_c7_undeclared_slot_ref_is_an_error_in_strict_mode():
    text = "---\nslots:\n  other: {kind: scalar}\n---\n\nuse /user:check-context\n"
    with pytest.raises(DocumentError, match="undeclared slot"):
        parse_document(text, strict_slots=True)
    # 非严格模式（现状兼容）：不报错
    assert parse_document(text).sections
