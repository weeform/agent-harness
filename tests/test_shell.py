"""M2 契约测试 — `harness.shell`（agent 方言层）。

契约（对应 docs/specs/harness-class-model.md 的 HarnessShell / FrontmatterPolicy / SectionPolicy / SlotBindings）：

S1 frontmatter 策略：按 canonical 顺序**原位**映射（keep / rename+invert / drop），不许重排键。
S2 槽位绑定：`command_ref` 由壳投射（claude `/user:{id}`、opencode `/{id}`）。
S3 条件块：按 agent 取舍；移除后**归一化空行**（`\n{3,}` → `\n\n`）。
S4 无方言差异的文档用恒等策略渲染 → 与原文逐字节相同。
S5 字节基线（单文档）：`canonical/commands/bootstrap-project.md` → `build/{claude,opencode}/commands/`。
S6 字节基线（组合产物）：`entry.md` + 11 个 Tier-1 模块 → `build/AGENTS.md`（inline）与
   `state/rendered/claude-entry.md`（import）。
S7 缺绑定 → 硬错并指出槽名（绝不留 `{{x}}` / 原文）。
S8 围栏内的槽位也要替换，且围栏定界符原样保留。
"""

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.document import parse_document  # noqa: E402
from harness.renderer import make_shell  # noqa: E402
from harness.shell import (  # noqa: E402
    FrontmatterPolicy,
    HarnessShell,
    SectionMode,
    ShellError,
    SlotBindings,
    shell_from_adapter,
)

ENTRY = REPO / "canonical/principles/entry.md"
MEM = REPO / "canonical/principles/memory"


def tier1_names():
    from harness.renderer import load_tier1

    return load_tier1(REPO)


def opencode_shell():
    import yaml

    adapter = yaml.safe_load((REPO / "adapters/opencode/adapter.yaml").read_text(encoding="utf-8"))
    return make_shell(REPO, "opencode", adapter)


def claude_shell():
    import yaml

    adapter = yaml.safe_load((REPO / "adapters/claude/adapter.yaml").read_text(encoding="utf-8"))
    return make_shell(REPO, "claude", adapter)


# --------------------------------------------------------------------------- #


def test_s1_frontmatter_is_mapped_in_place():
    text = "---\nmodel-invocable: false\ndescription: d\nallowed-tools: Bash, Write\n---\n\nbody\n"
    doc = parse_document(text)
    assert claude_shell().render_frontmatter(doc) == (
        "---\ndisable-model-invocation: true\ndescription: d\nallowed-tools: Bash, Write\n---\n"
    )
    assert opencode_shell().render_frontmatter(doc) == "---\ndescription: d\n---\n"


def test_s2_command_ref_is_projected_per_agent():
    doc = parse_document("# A\n\nsee /user:check-context\n")
    assert "/user-check-context" in opencode_shell().render_body(doc)
    assert "/user:check-context" in claude_shell().render_body(doc)


def test_s2_heading_and_frontmatter_command_refs_are_projected_per_agent():
    text = "---\ndescription: run /user:check-context\n---\n\n# Workspace (/user:check-context)\n\nbody\n"
    doc = parse_document(text)
    op = opencode_shell().render_document(doc)
    cl = claude_shell().render_document(doc)
    assert "description: run /user-check-context" in op
    assert "# Workspace (/user-check-context)" in op
    assert "description: run /user:check-context" in cl
    assert "# Workspace (/user:check-context)" in cl


def test_s3_conditionals_are_selected_and_blank_runs_normalized():
    text = "# A\n\n<!-- agent:claude -->\nclaude only\n<!-- /agent -->\n\n<!-- agent:opencode -->\nopencode only\n<!-- /agent -->\n\ntail\n"
    doc = parse_document(text)
    claude = claude_shell().render_body(doc)
    opencode = opencode_shell().render_body(doc)
    assert "claude only" in claude and "opencode only" not in claude
    assert "opencode only" in opencode and "claude only" not in opencode
    assert "\n\n\n" not in claude and "\n\n\n" not in opencode


def test_s4_identity_policy_is_byte_lossless():
    text = "# Title\n\nbody with /user:thing and `code`\n\n```bash\n/user:other\n```\n"
    doc = parse_document(text)
    shell = HarnessShell(
        agent="any",
        frontmatter=FrontmatterPolicy(allow=frozenset(), rename={}, invert=frozenset(), default="keep"),
        bindings=SlotBindings(command_ref=lambda ref: f"/{ref}"),
        sections=SectionMode(kind="none"),
    )
    assert shell.render_document(doc) == text


def test_s5_single_document_byte_baseline():
    src = REPO / "canonical/commands/user/bootstrap-project.md"
    doc = parse_document(src.read_text(encoding="utf-8"), path=str(src))
    for shell, target in [
        (claude_shell(), "build/claude/commands/user/bootstrap-project.md"),
        (opencode_shell(), "build/opencode/commands/user-bootstrap-project.md"),
    ]:
        assert shell.render_document(doc) == (REPO / target).read_text(encoding="utf-8"), target


def test_s6_composite_byte_baseline():
    entry = parse_document(ENTRY.read_text(encoding="utf-8"), path=str(ENTRY))
    modules = [parse_document((MEM / f"{n}.md").read_text(encoding="utf-8"), path=n) for n in tier1_names()]
    assert len(modules) == 11
    agents_md = opencode_shell().render_composite(entry, modules)
    assert agents_md == (REPO / "build/opencode/AGENTS.md").read_text(encoding="utf-8")
    claude_entry = claude_shell().render_composite(entry, modules)
    assert claude_entry == (REPO / "build/claude/CLAUDE.md").read_text(encoding="utf-8")


def test_s7_missing_binding_is_an_error():
    text = "# A\n\nuse /user:check-context\n"
    doc = parse_document(text)
    shell = HarnessShell(
        agent="none",
        frontmatter=FrontmatterPolicy(allow=frozenset(), rename={}, invert=frozenset(), default="keep"),
        bindings=SlotBindings(),  # 没有任何绑定
        sections=SectionMode(kind="none"),
    )
    with pytest.raises(ShellError, match="command_ref"):
        shell.render_document(doc)


def test_s8_fenced_slot_ref_is_projected_and_fence_preserved():
    text = "# A\n\n```bash\n# /user:handoff\n```\n"
    doc = parse_document(text)
    out = opencode_shell().render_body(doc)
    assert "# /user-handoff" in out
    assert out.count("```") == 2
