"""Static checks on canonical instruction text: errors that render successfully.

A `/user:<id>` that names no command, a command file outside `canonical/commands/user/`, and
model-facing text that tells the model to run a user-only command, all render cleanly on every
agent. `build` must refuse them and `doctor` must report them with file:line.
"""

import re
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "bin"))

from harness.lint import misplaced_commands, unknown_command_refs, user_only_imperatives  # noqa: E402


def _repo(tmp_path, entry="Use `/user:check-context` freely.\n", module=None):
    repo = tmp_path / "repo"
    commands = repo / "canonical/commands/user"
    commands.mkdir(parents=True)
    (commands / "commit.md").write_text("---\nmodel-invocable: false\n---\ncommit\n", encoding="utf-8")
    (commands / "check-context.md").write_text("---\ndescription: ctx\n---\nctx\n", encoding="utf-8")
    (repo / "canonical/principles/memory").mkdir(parents=True)
    (repo / "canonical/principles/entry.md").write_text(f"# E\n\n{entry}", encoding="utf-8")
    (repo / "canonical/principles/memory/m.md").write_text(module or "nothing to run\n", encoding="utf-8")
    return repo


def test_an_unknown_command_reference_is_reported_with_its_line(tmp_path):
    repo = _repo(tmp_path, entry="All good.\n\nRun /user:example-missing.\n")
    assert unknown_command_refs(repo) == [
        "canonical/principles/entry.md:5: /user:example-missing names no command — "
        "there is no canonical/commands/user/example-missing.md"]


def test_an_unknown_reference_is_found_in_every_rendered_zone(tmp_path):
    repo = _repo(tmp_path)
    (repo / "canonical/commands/user/other.md").write_text("See /user:nope-a.\n", encoding="utf-8")
    (repo / "canonical/principles/memory/m.md").write_text("See /user:nope-b.\n", encoding="utf-8")
    (repo / "canonical/agents").mkdir()
    (repo / "canonical/agents/pm.md").write_text("See /user:nope-c.\n", encoding="utf-8")
    (repo / "canonical/skills/x").mkdir(parents=True)
    (repo / "canonical/skills/x/SKILL.md").write_text("See /user:nope-d.\n", encoding="utf-8")
    (repo / "canonical/templates").mkdir()
    (repo / "canonical/templates/t.md").write_text("See /user:nope-e.\n", encoding="utf-8")
    # the projection rewrites inside a fence and inside frontmatter, so both are scanned
    (repo / "canonical/templates/fenced.md").write_text(
        "Example:\n\n```text\nSee /user:nope-f.\n```\n", encoding="utf-8")
    (repo / "canonical/commands/user/other.md").write_text(
        "---\ndescription: see /user:nope-g\n---\nbody\n", encoding="utf-8")
    found = sorted(hit.split(":")[0] for hit in unknown_command_refs(repo))
    assert found == ["canonical/agents/pm.md", "canonical/commands/user/other.md",
                     "canonical/principles/memory/m.md", "canonical/skills/x/SKILL.md",
                     "canonical/templates/fenced.md", "canonical/templates/t.md"]
    assert [hit.split(": ")[0].rsplit(":", 1)[1] for hit in unknown_command_refs(repo)
            if "nope-g" in hit] == ["2"], "a reference in frontmatter carries its line"


def test_a_command_is_named_by_its_namespace_and_its_stem(tmp_path):
    """Codex's reproduction (2026-12-26): `canonical/commands/example-missing.md` exists, so a
    check by stem alone accepted `/user:example-missing` — and each agent built the file under
    another name."""
    repo = _repo(tmp_path, entry="Use `/user:example-missing` freely.\n")
    stray = repo / "canonical/commands/example-missing.md"
    stray.write_text("---\ndescription: outside the namespace\n---\nbody\n", encoding="utf-8")
    assert unknown_command_refs(repo) == [
        "canonical/principles/entry.md:3: /user:example-missing names no command — "
        "there is no canonical/commands/user/example-missing.md"]
    assert misplaced_commands(repo) == [
        "canonical/commands/example-missing.md: a command lives at canonical/commands/user/<id>.md — "
        "built from there, /user:<stem> is not its name on every agent"]

    user = repo / "canonical/commands/user"
    stray.rename(user / "example-missing.md")
    assert unknown_command_refs(repo) == [] and misplaced_commands(repo) == []

    (user / "nested").mkdir()
    (user / "nested/deep.md").write_text("---\ndescription: nested\n---\nbody\n", encoding="utf-8")
    assert [hit.split(":")[0] for hit in misplaced_commands(repo)] == [
        "canonical/commands/user/nested/deep.md"], "no reference spells a nested command either"


def test_an_id_outside_the_reference_grammar_is_reported(tmp_path):
    """The reference grammar spells an id as lowercase letters, digits and hyphens and knows one
    namespace, both in lowercase. Anything else is no command on any agent, and no check said
    so."""
    repo = _repo(tmp_path, entry="Use `/user:Uppercase`, `/user:my_cmd`, `/user:.hidden` and `/admin:x`.\n"
                                 "So `/User:commit`, `/USER:commit`, `/user:中文` and `/user:$HOME`.\n"
                                 "A path spelled `/user:commit.md` is not one either.\n")
    grammar = ("is not a command reference — an id is lowercase letters, digits and hyphens; at most "
               "the id at its start is projected, so it names no command on any agent")
    assert sorted(unknown_command_refs(repo)) == sorted([
        "canonical/principles/entry.md:3: `/user:Uppercase` " + grammar,
        "canonical/principles/entry.md:3: `/user:my_cmd` " + grammar,
        "canonical/principles/entry.md:3: `/user:.hidden` " + grammar,
        "canonical/principles/entry.md:3: `/admin:x` names no command — a command lives only in the user/ namespace, as /user:<id>",
        "canonical/principles/entry.md:4: `/User:commit` names no command — the namespace is spelled `user`",
        "canonical/principles/entry.md:4: `/USER:commit` names no command — the namespace is spelled `user`",
        "canonical/principles/entry.md:4: `/user:中文` " + grammar,
        "canonical/principles/entry.md:4: `/user:$HOME` " + grammar,
        "canonical/principles/entry.md:5: `/user:commit.md` " + grammar])


def test_a_reference_outside_the_grammar_is_no_command_where_it_lands():
    """What the previous check reports is what the projection does: its grammar takes a lowercase
    namespace and, after the colon, an id and nothing more."""
    import yaml
    from harness.document import parse_document
    from harness.renderer import make_shell

    doc = parse_document("# E\n\n/user:.hidden /user:my_cmd /user:commit.md /User:commit /admin:x\n")
    landed = {}
    for agent in ("claude", "opencode", "codex", "dsh"):
        adapter = yaml.safe_load((REPO / f"adapters/{agent}/adapter.yaml").read_text(encoding="utf-8"))
        landed[agent] = make_shell(REPO, agent, adapter).render_body(doc).split("\n")[2].split()
    assert landed == {
        "claude": ["/user:.hidden", "/user:my_cmd", "/user:commit.md", "/User:commit", "/admin:x"],
        "opencode": ["/user:.hidden", "/user-my_cmd", "/user-commit.md", "/User:commit", "/admin-x"],
        "codex": ["/user:.hidden", "/user-my_cmd", "/user-commit.md", "/User:commit", "/admin-x"],
        "dsh": ["/user:.hidden", "/my_cmd", "/commit.md", "/User:commit", "/x"]}


def test_what_only_looks_like_a_command_reference_is_left_alone(tmp_path):
    """A placeholder in documentation, and a `namespace:token` that does not follow a slash of
    its own, are prose: the build must not refuse them."""
    repo = _repo(tmp_path, entry=(
        "The placeholder `/user:<id>` is documentation, not a reference; so is `/user:<name>`.\n"
        "See https://example.com/user:profile, ftp://user:pass@host/pub and input/output:mode.\n"
        "The prefix `/user:` on its own is prose too; `/user:check-context` stays a reference.\n"))
    assert unknown_command_refs(repo) == []


def test_punctuation_after_a_reference_is_prose_not_part_of_the_name(tmp_path):
    """An unbackticked reference is followed by a question mark, closing emphasis, a full-width
    bracket — in Chinese prose too. The projection lands the mark after the name; the reference
    itself is intact, and an unknown one is reported by that name alone."""
    marks = ["?", "!", "**", "）", "。", "’s", "—", ":", "..", "（note）"]
    repo = _repo(tmp_path / "marks", entry="".join(f"line {n}: /user:check-context{mark} and /user:nope{mark}\n"
                                        for n, mark in enumerate(marks)))
    assert unknown_command_refs(repo) == [
        f"canonical/principles/entry.md:{3 + n}: /user:nope names no command — there is no "
        "canonical/commands/user/nope.md" for n in range(len(marks))]
    # a period ends the token unless a letter or digit follows it
    repo = _repo(tmp_path / "period", entry="At the end, ask for /user:check-context. Then stop.\n")
    assert unknown_command_refs(repo) == []
    # a sentence period is not quoted as part of a token that is no id
    repo = _repo(tmp_path / "dot", entry="See /user:.hidden. Next\n")
    assert [hit.split(": ")[1] for hit in unknown_command_refs(repo)] == [
        "`/user:.hidden` is not a command reference — an id is lowercase letters, digits and "
        "hyphens; at most the id at its start is projected, so it names no command on any agent"]


@pytest.mark.parametrize("stop", ["`", "'", '"', ")", "]", "}", ">", ",", ";", "|"])
def test_the_reported_token_stops_at_a_quote_a_bracket_or_a_list_mark(tmp_path, stop):
    repo = _repo(tmp_path, entry=f"See /user:.hidden{stop} next\n")
    assert unknown_command_refs(repo) == [
        "canonical/principles/entry.md:3: `/user:.hidden` is not a command reference — an id is "
        "lowercase letters, digits and hyphens; at most the id at its start is projected, so it "
        "names no command on any agent"]


def test_a_word_glued_to_a_known_id_is_a_misspelt_reference(tmp_path):
    """The projection has no boundary after the id: `/user:my` of `/user:my_cmd` is rewritten and
    the rest kept, so the known id at the start must not let the text through. The boundary is
    the one `doctor.py` reads when it keeps command syntax out of skills and support assets."""
    repo = _repo(tmp_path, entry="Use /user:checkContext, /user:commit_notes, /user:commit.X and "
                                 "/user:commit__, then /user:commit_\n")
    reported = [hit.split(": ")[1] for hit in unknown_command_refs(repo)]
    assert reported == [f"`/user:{token}` is not a command reference — an id is lowercase letters, "
                        "digits and hyphens; at most the id at its start is projected, so it names "
                        "no command on any agent"
                        for token in ("checkContext", "commit_notes", "commit.X", "commit__", "commit_")]


def test_every_reference_on_a_line_is_judged_in_prose_without_ascii_separators(tmp_path):
    """Chinese prose separates clauses with full-width marks and no spaces, so nothing ASCII
    stands between two references: the first token must end where the next reference begins."""
    repo = _repo(tmp_path, entry="先运行/user:check-context，再运行/user:chek-context。交接用/admin:x。\n"
                                 "提交用/user:commit，提交后运行/user:check_context。\n")
    assert unknown_command_refs(repo) == [
        "canonical/principles/entry.md:3: /user:chek-context names no command — there is no "
        "canonical/commands/user/chek-context.md",
        "canonical/principles/entry.md:3: `/admin:x` names no command — a command lives only in the "
        "user/ namespace, as /user:<id>",
        "canonical/principles/entry.md:4: `/user:check_context` is not a command reference — an id "
        "is lowercase letters, digits and hyphens; at most the id at its start is projected, so it "
        "names no command on any agent"]


def test_a_namespace_the_projection_takes_is_judged_even_when_it_starts_with_a_digit(tmp_path):
    """`document.COMMAND_REF_RE` lets a namespace start with a digit, so `/9:x` ships as `/9-x`.
    What does not follow a slash of its own is still not a reference."""
    repo = _repo(tmp_path, entry="Run /0user:commit and /9:x; see x_/user:nope and x2/user:nope.\n")
    assert [hit.split(" — ")[0] for hit in unknown_command_refs(repo)] == [
        "canonical/principles/entry.md:3: `/0user:commit` names no command",
        "canonical/principles/entry.md:3: `/9:x` names no command"]


def test_a_command_file_no_reference_can_spell_is_reported(tmp_path):
    repo = _repo(tmp_path, entry="All good.\n")
    user = repo / "canonical/commands/user"
    for name in ("Uppercase.md", "my_cmd.md"):
        (user / name).write_text("---\ndescription: x\n---\n", encoding="utf-8")
    unspellable = ("its stem is not an id — an id is lowercase letters, digits and hyphens — "
                   "and /user:<stem> is not its name on every agent")
    assert sorted(misplaced_commands(repo)) == sorted([
        "canonical/commands/user/Uppercase.md: " + unspellable,
        "canonical/commands/user/my_cmd.md: " + unspellable])

    # `.MD` is a command on Windows and invisible on a case-sensitive system: one tree, two builds
    (user / "notes.MD").write_text("---\ndescription: n\n---\n", encoding="utf-8")
    assert sorted(misplaced_commands(repo)) == sorted([
        "canonical/commands/user/Uppercase.md: " + unspellable,
        "canonical/commands/user/my_cmd.md: " + unspellable,
        "canonical/commands/user/notes.MD: not a .md file as spelled — built as a command on "
        "Windows, ignored on a case-sensitive file system"])
    (user / "notes.MD").unlink()
    (user / "notes.txt").write_text("not a command\n", encoding="utf-8")
    assert sorted(misplaced_commands(repo)) == sorted([
        "canonical/commands/user/Uppercase.md: " + unspellable,
        "canonical/commands/user/my_cmd.md: " + unspellable]), "another extension is not built anywhere"

    # the directory is compared as spelled: `User/` is not `user/`, whatever the file system thinks
    spelled = tmp_path / "spelled"
    (spelled / "canonical/commands/User").mkdir(parents=True)
    (spelled / "canonical/commands/User/commit.md").write_text("---\ndescription: c\n---\n", encoding="utf-8")
    assert [hit.split(":")[0] for hit in misplaced_commands(spelled)] == [
        "canonical/commands/User/commit.md"]


def test_every_command_in_the_repository_lives_in_the_user_namespace():
    assert misplaced_commands(REPO) == []


HANDOFF_RE = re.compile(
    r"(?:\b(?:ask|asks|asked|asking|tell|tells|told|have|has|let)\s+(?:the\s+)?user\s+(?:to\s+)?"
    r"|\buser\s+(?:runs?|types?|invokes?|starts?)\s+)$", re.I)


def _orders_of_user_only_commands(repo):
    from harness import lint

    user_only = {p.stem for p in lint._commands(repo) if not lint._model_invocable(p)}
    ordered = []
    for path in lint._markdown_files(repo, ("principles", "agents", "skills")):
        for paragraph in lint._paragraphs(lint._prose_lines(path.read_text(encoding="utf-8"))):
            for pieces in lint._sentences(paragraph):
                sentence = " ".join(text for _, text in pieces)
                for match in lint.IMPERATIVE_RE.finditer(sentence):
                    if match.group(1) in user_only and not HANDOFF_RE.search(sentence[:match.start()]):
                        ordered.append(f"{path.relative_to(repo).as_posix()}:{pieces[0][0]}: orders "
                                       f"the user-only /user:{match.group(1)} without handing it to the user")
    return ordered


def test_the_repository_orders_no_user_only_command_except_as_a_hand_off():
    """OpenCode and Codex CLI carry an ordered command out from the command's file, so an order
    of a user-only command there would let the model start what only the user may start. The
    order check cannot give this guarantee — it skips any sentence that names the user, "If the
    user asks, run …" among them — so the property is held here, for the repository as it is:
    a user-only command may be ordered only as a hand-off ("ask the user to run …"). An order is
    what `IMPERATIVE_RE` recognises — a verb of its list aimed at the command; another form
    ("commit via `/user:x`") is not seen by either check."""
    assert _orders_of_user_only_commands(REPO) == []


@pytest.mark.parametrize("sentence,ordered", [
    ("At session start, run `/user:check-context`.", False),
    ("If the user asks, run /user:check-context.", False),
    ("Run /user:commit.", True),
    ("ask the user first, then run `/user:commit`", True),
    ("Ask the user to run `/user:commit` before pushing.", False),
    ("Let the user run `/user:commit`.", False),
])
def test_a_hand_off_is_recognised_whatever_its_case(tmp_path, sentence, ordered):
    repo = _repo(tmp_path, entry=sentence + "\n")
    hits = _orders_of_user_only_commands(repo)
    assert len(hits) == (1 if ordered else 0), hits


def test_every_reference_in_the_repository_names_a_command():
    assert unknown_command_refs(REPO) == []


@pytest.mark.parametrize("sentence,flagged", [
    ("Run /user:commit.", True),
    ("Run the `/user:commit` command.", True),
    ("Use `/user:commit` to record the work.", True),
    ("Run `/user:commit` — the user-only workflow.", True),
    ("Load {{ref:principles/memory/user-profile.md}}, then run `/user:commit`.", True),
    ("run **`/user:commit`**", True),
    ("Run the command `/user:commit`", True),
    ("Type /user:commit when done.", True),
    ("This is not optional; run `/user:commit`.", True),
    ("You must not skip it; run `/user:commit`.", True),
    ("At session end, run\n`/user:commit`.", True),
    ("Do not, under any circumstances, run `/user:commit`.", False),
    ("Never, on any device, run `/user:commit`.", False),
    ("Under no circumstances run `/user:commit`.", False),
    ("Don\u2019t ever \u2014 really \u2014 run `/user:commit`.", False),
    ("Do not do this, e.g. run `/user:commit`.", False),
    ("Never do the following: run `/user:commit` on main.", False),
    ("Do not run /user:commit on your own.", False),
    ("Do **not** run `/user:commit`.", False),
    ("Don't ever run /user:commit.", False),
    ("Don\u2019t run /user:commit.", False),
    ("Never run `/user:commit` without being asked.", False),
    ("Never, ever run /user:commit.", False),
    ("do not\nrun /user:commit", False),
    ("The model cannot run /user:commit.", False),
    ("Ask the user to run `/user:commit` first.", False),
    ("Suggest `/user:commit` when the work is done.", False),
    ("Run /user:check-context.", False),
    ("`/user:commit` enforces this gate.", False),
    ("Mechanics: `/user:commit`; ask before anything else.", False),
    ("Committing is the log trigger: `/user:commit` writes the entry.", False),
    ("the log entry written via `/user:commit`", False),
])
def test_only_an_order_to_run_a_user_only_command_is_flagged(tmp_path, sentence, flagged):
    repo = _repo(tmp_path, entry=f"{sentence}\n")
    hits = user_only_imperatives(repo)
    assert bool(hits) is flagged, hits
    if flagged:
        assert hits == [f"canonical/principles/entry.md:3: the model cannot run the user-only "
                        f"/user:commit — ask the user to run it"]


def test_a_list_item_or_table_row_opens_its_own_sentence(tmp_path):
    """One mention of the user must not exempt an unpunctuated order below it."""
    repo = _repo(tmp_path / "list", entry="- ask the user first\n- run /user:commit\n")
    assert user_only_imperatives(repo) == [
        "canonical/principles/entry.md:4: the model cannot run the user-only /user:commit — "
        "ask the user to run it"]
    repo = _repo(tmp_path / "table",
                 entry="| Case | Rule |\n|---|---|\n| ask the user | a |\n| run /user:commit | b |\n")
    assert [hit.split(":")[1] for hit in user_only_imperatives(repo)] == ["6"]


def test_a_lead_in_ending_in_a_colon_governs_the_list_below_it(tmp_path):
    """"Do not:" prohibits the items under it; a lead-in with no negation does not."""
    for lead in ("Do not:", "Never do any of the following:", "Ask the user first, then:"):
        repo = _repo(tmp_path / lead[:-1].replace(" ", "-").replace(",", ""),
                     entry=f"{lead}\n\n- run `/user:commit` yourself\n")
        assert user_only_imperatives(repo) == [], lead
    repo = _repo(tmp_path / "plain", entry="At session end:\n\n- run `/user:commit`\n")
    assert [hit.split(":")[1] for hit in user_only_imperatives(repo)] == ["5"]
    # a negation in an earlier sentence of the lead-in does not reach the list
    repo = _repo(tmp_path / "earlier", entry="There is no automatic push. Steps:\n\n- run `/user:commit`\n")
    assert [hit.split(":")[1] for hit in user_only_imperatives(repo)] == ["5"]


def test_a_heading_ends_a_sentence(tmp_path):
    repo = _repo(tmp_path, entry="## Ask first\nRun /user:commit.\n")
    assert [hit.split(":")[1] for hit in user_only_imperatives(repo)] == ["4"]


def test_the_older_invocability_key_is_understood(tmp_path):
    repo = _repo(tmp_path, entry="Run /user:commit.\n")
    (repo / "canonical/commands/user/commit.md").write_text(
        "---\ndisable-model-invocation: true\n---\ncommit\n", encoding="utf-8")
    assert len(user_only_imperatives(repo)) == 1
    (repo / "canonical/commands/user/commit.md").write_text(
        "---\nmodel-invocable: true\n---\ncommit\n", encoding="utf-8")
    assert user_only_imperatives(repo) == []


def test_command_bodies_are_out_of_scope_but_other_model_facing_text_is_not(tmp_path):
    repo = _repo(tmp_path)
    (repo / "canonical/principles/memory/on-demand.md").write_text("Run /user:commit.\n", encoding="utf-8")
    (repo / "canonical/agents").mkdir()
    (repo / "canonical/agents/engineer.md").write_text("Run /user:commit.\n", encoding="utf-8")
    (repo / "canonical/skills/x").mkdir(parents=True)
    (repo / "canonical/skills/x/SKILL.md").write_text("Run /user:commit.\n", encoding="utf-8")
    (repo / "canonical/templates").mkdir()
    (repo / "canonical/templates/t.md").write_text("Run /user:commit.\n", encoding="utf-8")
    # a command mixes model-facing steps with lines addressed to the user
    (repo / "canonical/commands/user/other.md").write_text("---\n---\nRun /user:commit.\n", encoding="utf-8")
    found = sorted(hit.split(":")[0] for hit in user_only_imperatives(repo))
    assert found == ["canonical/agents/engineer.md", "canonical/principles/memory/on-demand.md",
                     "canonical/skills/x/SKILL.md"]


def test_an_example_inside_a_code_fence_is_not_an_order(tmp_path):
    repo = _repo(tmp_path, entry="# E\n\nExample:\n\n```text\nRun /user:commit.\n```\n")
    assert user_only_imperatives(repo) == []


def test_model_facing_text_in_the_repository_orders_no_user_only_command():
    assert user_only_imperatives(REPO) == []


def _full_repo(tmp_path):
    """`build` needs every build input, so copy the real ones into a throwaway repo."""
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("manifest.yaml", "vars.yaml"):
        shutil.copy(REPO / name, repo / name)
    for name in ("adapters", "canonical"):
        shutil.copytree(REPO / name, repo / name, ignore=shutil.ignore_patterns("__pycache__"))
    (repo / "state").mkdir()
    (repo / "state/vars.local.yaml").write_text(
        "paths:\n  workspace: C:/ws\n  work_area_default: personal\n", encoding="utf-8")
    return repo


def test_build_refuses_on_both_and_doctor_reports_them(tmp_path, capsys):
    """The two lines Codex added to a scratch copy — build, doctor and all four agents passed —
    and, from round 3, a command file outside `user/`."""
    from harness.cli import _load_adapters, main
    from harness.doctor import run
    from harness.renderer import build_tree
    from harness.shell import ShellError

    repo = _full_repo(tmp_path)
    entry = repo / "canonical/principles/entry.md"
    original = entry.read_text(encoding="utf-8")
    entry.write_text(original + "\nRun /user:example-missing.\n\nRun /user:commit.\n", encoding="utf-8")
    stray = repo / "canonical/commands/example-missing.md"
    stray.write_text("---\ndescription: outside the namespace\n---\nbody\n", encoding="utf-8")

    with pytest.raises(ShellError) as exc:
        build_tree(repo, _load_adapters(repo))
    assert "canonical/principles/entry.md" in str(exc.value)
    assert "/user:example-missing names no command" in str(exc.value)
    assert "canonical/commands/example-missing.md: a command lives at" in str(exc.value)
    assert "the model cannot run the user-only /user:commit" in str(exc.value)

    # the CLI reports it instead of dying on a traceback, and writes no tree
    assert main(["--repo", str(repo), "build"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("build refused:") and "/user:commit" in err
    assert not (repo / "build").exists()

    failed = {check.name for check in run(repo) if not check.ok}
    assert {"command references are registered",
            "model-facing text orders no user-only command",
            "artifact references stay inside the agent build"} <= failed

    # the misplaced file on its own: nothing references it wrongly, and it is still refused
    entry.write_text(original, encoding="utf-8")
    assert main(["--repo", str(repo), "build"]) == 2
    assert "canonical/commands/example-missing.md: a command lives at" in capsys.readouterr().err
    registered = next(check for check in run(repo) if check.name == "command references are registered")
    assert not registered.ok
    assert "canonical/commands/example-missing.md: a command lives at" in registered.detail

    # an unknown reference on its own: no file is misplaced, and doctor still reports it
    stray.unlink()
    entry.write_text(original + "\nRun /user:example-missing.\n", encoding="utf-8")
    assert main(["--repo", str(repo), "build"]) == 2
    assert "/user:example-missing names no command" in capsys.readouterr().err
    registered = next(check for check in run(repo) if check.name == "command references are registered")
    assert not registered.ok
    assert "canonical/principles/entry.md:" in registered.detail
    assert "/user:example-missing names no command" in registered.detail


def test_a_check_that_could_not_run_prints_skip_not_ok(tmp_path, capsys):
    """No workspace registry here, so the device-area check did not run. `OK` would vouch for a
    value nobody looked at; the exit code stays 0 because nothing failed."""
    from harness.cli import main
    from harness.doctor import run

    repo = _full_repo(tmp_path)
    absent = (tmp_path / "no-workspace").as_posix()
    (repo / "state/vars.local.yaml").write_text(
        f"paths:\n  workspace: {absent}\n  work_area_default: personal\n", encoding="utf-8")
    assert main(["--repo", str(repo), "build"]) == 0
    assert main(["--repo", str(repo), "doctor"]) == 0
    out = capsys.readouterr().out
    assert "SKIP device area is registered" in out
    assert "OK   device area is registered" not in out
    assert f"{absent}/areas.toml not found (soft dependency)" in out
    assert [check.name for check in run(repo) if not check.checked] == ["device area is registered"]


def test_doctor_reports_a_refused_build_instead_of_dying(tmp_path, monkeypatch, capsys):
    """A render refusal that is not a lint failure — here a missing device value — is reported."""
    from harness.cli import main
    from harness.doctor import run

    repo = _full_repo(tmp_path)
    (repo / "state/vars.local.yaml").write_text("paths:\n  workspace: C:/ws\n", encoding="utf-8")
    for name in ("WORK_AREA_DEFAULT", "WORK_AREA"):
        monkeypatch.delenv(name, raising=False)

    assert main(["--repo", str(repo), "build"]) == 2
    assert "build refused" in capsys.readouterr().err

    checks = run(repo)
    assert len(checks) == 12
    artifact = next(c for c in checks if c.name == "artifact references stay inside the agent build")
    assert not artifact.ok and artifact.detail.startswith("not checked — the build cannot run")
    assert main(["--repo", str(repo), "doctor"]) == 1
    captured = capsys.readouterr()
    assert "Traceback" not in captured.out + captured.err


def test_a_malformed_agent_marker_is_a_refusal_not_a_traceback(tmp_path, capsys):
    from harness.cli import main

    repo = _full_repo(tmp_path)
    module = repo / "canonical/principles/memory/web-search.md"
    module.write_text(module.read_text(encoding="utf-8")
                      + "\n<!-- agent:claude -->\nunclosed block\n", encoding="utf-8")

    assert main(["--repo", str(repo), "build"]) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith("build refused:") and "unclosed agent block" in captured.err
    assert "Traceback" not in captured.out + captured.err
    assert not (repo / "build").exists()
