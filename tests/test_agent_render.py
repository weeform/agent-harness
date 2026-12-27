"""M2c 契约测试 — agent 渲染（overlay 注入 + 不折行，决定 (b)）。

A1 canonical 保留标识键（name/description），`model`/`tools` 由 overlay 拥有 → 被丢弃后按 overlay 顺序注入。
A2 字节基线（模折叠）：4 个 agent × 2 个壳，输出 == 现有 build 产物**去折行**后逐字节相同。
A3 不折行：description 必须是单行（决定 (b)）。
A4 overlay 顺序被保留（tools 在 model 之前 / mode 在 model 之前）。
"""

import re
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.document import parse_document  # noqa: E402
from harness.renderer import make_shell  # noqa: E402
from harness.shell import (  # noqa: E402
    FrontmatterPolicy,
    HarnessShell,
    SectionMode,
    SlotBindings,
    shell_from_adapter,
)

AGENTS = sorted((REPO / "canonical/agents").glob("*.md"))
VARS = yaml.safe_load((REPO / "vars.yaml").read_text(encoding="utf-8"))


def shells():
    out = {}
    for agent in ("claude", "opencode"):
        adapter = yaml.safe_load((REPO / f"adapters/{agent}/adapter.yaml").read_text(encoding="utf-8"))
        out[agent] = make_shell(REPO, agent, adapter)
    return out


def overlay_for(agent: str, name: str) -> dict:
    p = REPO / f"adapters/{agent}/overlays/agents/{name}.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {} if p.exists() else {}


def resolve_var(path: str) -> str:
    """${vars.models.opencode.<agent>} → value (the renderer's job; here a literal lookup)."""
    m = re.fullmatch(r"\$\{vars\.([\w.]+)\}", path)
    if not m:
        return path
    node = VARS
    for part in m.group(1).split("."):
        node = node[part]
    return str(node)


def unfold(text: str) -> str:
    """Collapse YAML folded continuation lines back into single lines (reference side only)."""
    out, buf = [], None
    for line in text.splitlines():
        if buf is not None and line.startswith("  ") and not line.strip().startswith("-"):
            buf += " " + line.strip()
            continue
        if buf is not None:
            out.append(buf)
            buf = None
        if line.startswith("description: "):
            buf = line
        else:
            out.append(line)
    if buf is not None:
        out.append(buf)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


@pytest.mark.parametrize("agent", ["claude", "opencode"])
def test_a1_agent_frontmatter_is_assembled(agent):
    doc = parse_document((REPO / "canonical/agents/architect.md").read_text(encoding="utf-8"))
    shell = shells()[agent]
    out = shell.render_agent(doc, overlay_for(agent, "architect"), resolve_var)
    head = out.split("---\n")[1]
    keys = [line.split(":")[0] for line in head.splitlines() if line and not line.startswith(" ")]
    if agent == "claude":
        assert keys == ["name", "description", "tools", "model"]
    else:
        assert keys == ["name", "description", "mode", "model"]


@pytest.mark.parametrize("agent", ["claude", "opencode"])
@pytest.mark.parametrize("path", AGENTS, ids=[p.name for p in AGENTS])
def test_a2_agent_byte_baseline_modulo_folding(agent, path):
    built = REPO / f"build/{agent}/agents/{path.name}"
    doc = parse_document(path.read_text(encoding="utf-8"), path=str(path))
    out = shells()[agent].render_agent(doc, overlay_for(agent, path.stem), resolve_var)
    assert out == unfold(built.read_text(encoding="utf-8")), f"{agent}/{path.name}"


def test_a3_description_is_not_folded():
    doc = parse_document((REPO / "canonical/agents/architect.md").read_text(encoding="utf-8"))
    out = shells()["claude"].render_agent(doc, overlay_for("claude", "architect"), resolve_var)
    desc = [l for l in out.splitlines() if l.startswith("description: ")][0]
    assert len(desc) > 80
    assert "\n " not in out.split("---\n")[1]  # 没有续行


def test_a4_overlay_order_is_preserved():
    doc = parse_document((REPO / "canonical/agents/pm.md").read_text(encoding="utf-8"))
    overlay = {"zeta": "1", "alpha": "2"}
    out = shells()["opencode"].render_agent(doc, overlay)
    keys = [l.split(":")[0] for l in out.split("---\n")[1].splitlines() if l and not l.startswith(" ")]
    assert keys[-2:] == ["zeta", "alpha"]
