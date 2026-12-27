"""DSH adapter contract — commands and agent cards are projected, not copied.

The DSH adapter is the first one that deploys no `commands/` and no `agents/` directory:
DSH has no markdown command registry and no markdown agent definition, so both axes are
projected into `skills/` (user-invocable for commands, model-only for role cards). These
tests pin that shape and the projections that make it readable.
"""

import re
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.renderer import _emit, build_tree, command_rel, make_shell, role_skill_name  # noqa: E402

SKILLS = {"investigation-protocol", "log", "subagent-delegation", "todo", "workflow-discipline"}
ROLES = {"role-architect", "role-engineer", "role-pm", "role-researcher"}
COMMANDS = {p.stem for p in (REPO / "canonical/commands").rglob("*.md")}


def adapter() -> dict:
    return yaml.safe_load((REPO / "adapters/dsh/adapter.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def tree() -> dict:
    return build_tree(REPO, {"dsh": adapter()})


def frontmatter(text: str) -> dict:
    """Minimal top-level frontmatter read — the artifacts are emitted by us, not parsed by YAML."""
    block = text.split("---\n", 2)[1]
    out = {}
    for line in block.splitlines():
        key, _, value = line.partition(":")
        out[key.strip()] = value.strip()
    return out


def test_d1_shape_has_no_command_or_agent_directories(tree):
    assert "build/dsh/AGENTS.md" in tree
    assert not [p for p in tree if p.startswith("build/dsh/commands/")]
    assert not [p for p in tree if p.startswith("build/dsh/agents/")]

    dirs = {p.split("/")[3] for p in tree if p.startswith("build/dsh/skills/")}
    assert dirs == SKILLS | ROLES | COMMANDS
    assert len(dirs) == len(SKILLS | ROLES | COMMANDS)


def test_d2_entry_is_one_flat_file_within_the_instruction_budget(tree):
    text = tree["build/dsh/AGENTS.md"]
    assert len(text.encode("utf-8")) < 65536, "DSH budgets 65536 bytes per instruction chain"
    assert "{{" not in text and "}}" not in text, "unresolved slots must fail the build, not ship"
    # Tier-1 is inlined: the file must carry module bodies, not import lines.
    assert "@./memory/" not in text
    assert "## File Priority & Conflict Resolution" in text


def test_d3_commands_become_user_invocable_skills(tree):
    for name in COMMANDS:
        text = tree[f"build/dsh/skills/{name}/SKILL.md"]
        meta = frontmatter(text)
        assert meta["name"] == name
        assert meta["description"], f"{name} needs a description for the / menu"
        assert meta["user-invocable"] == "true"
        # user-only commands stay hidden from the model catalog (same axis as claude)
        source = (REPO / "canonical/commands").rglob(f"{name}.md")
        canonical = next(source).read_text(encoding="utf-8")
        if re.search(r"^model-invocable:\s*false", canonical, re.M):
            assert meta["disable-model-invocation"] == "true", name
        else:
            assert "disable-model-invocation" not in meta, name


def test_d4_role_cards_become_model_only_skills(tree):
    for name in ROLES:
        meta = frontmatter(tree[f"build/dsh/skills/{name}/SKILL.md"])
        assert meta["name"] == name
        assert meta["description"]
        assert meta["user-invocable"] == "false", "role cards must stay out of the / menu"
        assert "disable-model-invocation" not in meta, "the model must be able to load them"
        assert "model" not in meta and "tools" not in meta


def test_d5_command_syntax_is_projected_to_the_bare_name(tree):
    offenders = []
    for rel, text in tree.items():
        if rel.startswith("build/dsh/") and "/user:" in text:
            offenders.append(rel)
    assert not offenders, f"/user: references survived projection: {offenders[:5]}"
    assert "/consult" in tree["build/dsh/skills/consult/SKILL.md"]
    # the shell helper is the single place that decides this
    shell = make_shell(REPO, "dsh", adapter())
    assert shell.bindings.resolve("command_ref", "user:commit") == "/commit"


def test_d6_every_dsh_path_in_an_artifact_is_produced_by_the_build(tree):
    """A projected `~/.dsh/...` path that the build does not emit only fails at run time.

    Only deployed asset roots are checked: commands also name runtime scratch paths
    (`~/.dsh/cache/…`, `~/.dsh/token_usage.json`) that a session creates on demand.
    """
    pattern = re.compile(r"~/\.dsh/([A-Za-z0-9._/-]+)")
    deployed_roots = ("memory/", "skills/", "scripts/", "templates/", "patterns/",
                      "schemas/", "reference/")
    missing = []
    for rel, text in tree.items():
        if not rel.startswith("build/dsh/"):
            continue
        for match in pattern.finditer(text):
            target = match.group(1).rstrip(".,;:)`'\"")
            if not target.startswith(deployed_roots):
                continue
            if "." not in Path(target).name or "XXXX" in target:
                continue
            if f"build/dsh/{target}" not in tree:
                missing.append(f"{rel}: ~/.dsh/{target}")
    assert not missing, missing[:10]


def test_d7_projection_helpers_and_collision_guard():
    skill_adapter = adapter()
    assert command_rel(skill_adapter, "user/commit.md") == "skills/commit/SKILL.md"
    assert role_skill_name(skill_adapter, "engineer") == "role-engineer"

    # a non-projecting adapter keeps the historical layout
    assert command_rel({"commands": {"path_style": "flat"}}, "user/commit.md") == "commands/user-commit.md"
    assert command_rel({}, "user/commit.md") == "commands/user/commit.md"

    with pytest.raises(ValueError, match="collides"):
        _emit({"build/dsh/skills/log/SKILL.md": "a"}, "build/dsh/skills/log/SKILL.md", "b", "test")


def test_d8_malformed_skill_identity_fails_the_build():
    """DSH silently skips a skill whose name/description it cannot use — fail here instead."""
    from harness.document import parse_document
    from harness.shell import ShellError

    shell = make_shell(REPO, "dsh", adapter())
    good = parse_document("---\ndescription: d\n---\n\nbody\n", path="x.md")
    with pytest.raises(ShellError, match="kebab-case"):
        shell.render_named_skill(good, "My_Skill")
    with pytest.raises(ShellError, match="description"):
        shell.render_named_skill(parse_document("---\nname: x\n---\n\nbody\n", path="x.md"), "ok")
    assert shell.render_named_skill(good, "ok").startswith("---\nname: ok\n")
