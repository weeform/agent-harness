"""Deployed OpenCode prompt invariants.

`build/opencode/AGENTS.md` is what `~/.config/opencode/AGENTS.md` is a copy of, i.e. the
always-on harness prompt. These assertions pin properties that are easy to
break silently while editing memory (DESIGN §10.3), and check that the build is a
render of the current sources rather than a hand-edited artifact. The audit in
`tests/fixtures/opencode-harness-audit.md` stays a readable record, not a hash.
"""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))
PROMPT = REPO / "build" / "opencode" / "AGENTS.md"
AUDIT = REPO / "tests" / "fixtures" / "opencode-harness-audit.md"


def _prompt() -> str:
    assert PROMPT.is_file(), "run `cfg render` first"
    return PROMPT.read_text(encoding="utf-8")


def test_no_canonical_dialect_survives_rendering():
    assert "/user:" not in _prompt()


def test_no_agent_conditional_markers_leak():
    assert "<!-- agent" not in _prompt()


def test_all_config_repo_pointers_exist():
    text = _prompt()
    assert not re.search(r"\{\{ref:[A-Za-z0-9]", text), "unrendered ref slot leaked into the prompt"
    assert "$CONFIG_REPO" not in text, "the repo path must not appear in live content any more"
    refs = sorted(set(re.findall(r"(?:~/\.config/opencode|~/)[A-Za-z0-9._\-/]+", text)))
    assert refs, "expected rendered asset pointers"


def test_no_deployed_layout_memory_pointers():
    text = _prompt()
    assert "~/.claude/memory" not in text
    assert not re.search(r"(?<![\w./-])memory/[a-z0-9-]+\.md", text)


def test_env_values_are_baked_not_injected():
    """D10: device values are baked into the build; the prompt must carry no env slot."""
    text = _prompt()
    assert "{{env:" not in text, "unrendered env slot in the prompt"
    assert "$WORKSPACE" not in text, "the prompt must not depend on a runtime env var"
    assert "$WORK_AREA_DEFAULT" not in text


def test_no_legacy_env_path_roots():
    """`$CLAUDE_CONFIG` roots (rooted or bare) dangle on OpenCode; use $CONFIG_REPO."""
    assert "$CLAUDE_CONFIG" not in _prompt()
    commands = sorted((REPO / "build" / "opencode" / "commands").glob("*.md"))
    offenders = [p.name for p in commands if "$CLAUDE_CONFIG" in p.read_text(encoding="utf-8")]
    assert not offenders, f"legacy env references in deployed commands: {offenders}"


def test_rendered_commands_have_no_marker_leakage():
    offenders = [p.name for p in sorted((REPO / "build/opencode/commands").glob("*.md"))
                 if "<!-- agent" in p.read_text(encoding="utf-8")]
    assert not offenders, f"agent markers leaked into rendered commands: {offenders}"


def test_check_context_has_an_opencode_measurement_path():
    text = (REPO / "build/opencode/commands/user-check-context.md").read_text(encoding="utf-8")
    assert "context-usage.py" in text
    assert "built-in `/context`" not in text, "claude-only instruction not filtered out"
    assert "VS Code status bar" not in text, "claude-only note not filtered out"


def test_agents_where_the_model_cannot_start_a_command_say_how_to_run_one():
    """OpenCode commands are TUI-only and Codex's are not the model's to invoke: an order to run
    one is dead there unless the entry restates it. One agent block does that for every order,
    and the two agents where the model can start a command carry no such rule."""
    rule = "read its file — `{home}/commands/user-<id>.md` — and do what it says"
    for agent, home in (("opencode", "~/.config/opencode"), ("codex", "~/.codex")):
        text = (REPO / "build" / agent / "AGENTS.md").read_text(encoding="utf-8")
        assert rule.format(home=home) in text, agent
        # the split cannot lean on `model-invocable`: neither agent deploys that key
        assert "One they only name is the user's to run: ask for it" in text, agent
    codex = (REPO / "build/codex/AGENTS.md").read_text(encoding="utf-8")
    assert "Whether the user has a `/user-<id>` entry at all is unverified here" in codex
    for agent, name in (("claude", "CLAUDE.md"), ("dsh", "AGENTS.md")):
        assert "do what it says" not in (REPO / "build" / agent / name).read_text(encoding="utf-8"), agent


def test_area_resolver_is_reachable_from_the_prompt():
    """The workspace pointer survives: the prompt says where the resolver lives
    without restating the routing rules (they live in the /log skill and the
    workspace repo's own AGENTS.md)."""
    text = _prompt()
    assert "## Workspace Paths (pointer)" in text
    assert "scripts/area.py" in text
    assert not re.search(r"\$WORK_AREA(?![_A-Z])", text), "bare $WORK_AREA is back"


def test_load_bearing_triggers_survive_trimming():
    """Phrases another file depends on by name, or that nothing else carries.

    Demoting a module to /recover, /handoff and /log is safe only while these
    survive in the always-on prompt: the session-start trigger, the delegation
    gate (subagents.md points here), the SESSION-BOOTSTRAP section names
    (bootstrap-project.md points here), the log entry type, and the pre-work
    clean-tree check.
    """
    text = _prompt()
    for phrase in ("SESSION-BOOTSTRAP.md", "SCOPE CHECK", "DELEGATE", "Handoff Notes",
                   "[session]", "dirty paths"):
        assert phrase in text, f"load-bearing trigger lost from the prompt: {phrase}"


def test_build_artifact_is_a_fresh_render_of_canonical():
    """The artifact must equal a render of the current sources — nothing else.

    A stored hash cannot be checked: `build/` is gitignored and embeds this device's
    values (`state/vars.local.yaml`), so a committed sha only describes the machine that
    wrote it. Worse, it goes red on every legitimate content edit. Re-rendering in the
    test keeps the real invariant: red means "stale or hand-edited", never "someone
    changed canonical".
    """
    import yaml

    from harness.renderer import build_tree

    adapters = {"opencode": yaml.safe_load(
        (REPO / "adapters/opencode/adapter.yaml").read_text(encoding="utf-8"))}
    fresh = build_tree(REPO, adapters, agents=["opencode"])["build/opencode/AGENTS.md"]
    assert _prompt() == fresh, "build/opencode/AGENTS.md is stale or hand-edited — run `harness build`"


def test_the_audit_carries_no_stored_hash():
    """A hand-refreshed sha is a signature nobody can verify — keep it out of the audit."""
    audit = AUDIT.read_text(encoding="utf-8")
    assert not re.search(r"sha256: `[0-9a-f]{64}`", audit), \
        "the audit pins a build hash again — see test_build_artifact_is_a_fresh_render_of_canonical"
