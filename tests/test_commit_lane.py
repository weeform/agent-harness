"""The commit review lane classifier — the single source of "is this commit significant".

The gate used to be judged by file count and by doubt; these tests pin the
replacement rule so it cannot drift back into counting files.
"""

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "canonical" / "scripts" / "commit-lane.py"


def _load():
    spec = importlib.util.spec_from_file_location("commit_lane", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lane_mod = _load()


@pytest.mark.parametrize("path,mode,expected", [
    ("src/app.py", "", "code"),
    ("canonical/principles/entry.md", "", "instruction"),
    ("canonical/scripts/commit-lane.py", "", "code"),
    ("AGENTS.md", "", "instruction"),
    ("AGENTS.concise.md", "", "instruction"),
    ("CLAUDE.local.md", "", "instruction"),
    ("memory/identity.md", "", "instruction"),
    ("templates/prompt.md", "", "instruction"),
    (".claude/rules/security.md", "", "instruction"),
    (".claude/commands/commit.md", "", "instruction"),
    (".github/prompts/review.prompt.md", "", "instruction"),
    (".codex/prompts/x.md", "", "instruction"),
    ("docs/commands/index.md", "", "docs"),
    ("pyproject.toml", "", "config"),
    ("Dockerfile", "", "config"),
    (".gitattributes", "", "config"),
    ("scripts/launchd/sync.plist", "", "config"),
    ("db/migrations/001_init.sql", "", "schema"),
    ("tests/test_app.py", "", "test"),
    ("src/app_test.go", "", "test"),
    ("data/prices.csv", "", "data"),
    ("reports/weekly/2026-11-06.md", "", "docs"),
    ("notes/epoll.html", "", "docs"),
    ("src/components/button.css", "", "code"),
    (".gitignore", "", "housekeeping"),
    ("LICENSE", "", "housekeeping"),
    (".claude/skills", "120000", "instruction"),
    (".agents/skills", "120000", "instruction"),
    ("src/app.py", "120000", "code"),
    ("docs/skills", "120000", "docs"),
    ("tools", "120000", "unknown"),
    ("vendor/lib", "160000", "config"),
    ("docs/vendor", "160000", "config"),
    (".env.local", "", "security"),
    ("config/server.pem", "", "security"),
    ("assets/logo.unknown-ext", "", "unknown"),
])
def test_classify(path, mode, expected):
    assert lane_mod.classify(path, mode) == expected


@pytest.mark.parametrize("classes,expected", [
    ({"docs"}, "skip"),
    ({"docs", "data", "housekeeping"}, "skip"),
    ({"code"}, "review"),
    ({"docs", "code"}, "review"),
    ({"instruction"}, "review"),
    ({"unknown"}, "ask"),
    ({"docs", "unknown"}, "ask"),
    ({"docs", "code", "unknown"}, "review"),
    (set(), "none"),
])
def test_lane(classes, expected):
    assert lane_mod.lane(classes) == expected


def test_file_count_does_not_decide_the_lane():
    """The old rule made >3 files significant; a five-file docs commit is still skip."""
    many_docs = {"reports/a.md", "reports/b.md", "logs/c.md", "logs/d.md", "docs/e.md"}
    assert lane_mod.lane({lane_mod.classify(p) for p in many_docs}) == "skip"


def test_one_code_file_outweighs_many_docs():
    paths = ["reports/a.md", "logs/b.md", "docs/c.md", "src/app.py"]
    assert lane_mod.lane({lane_mod.classify(p) for p in paths}) == "review"


def test_a_rename_classifies_both_paths():
    """Moving a rule file into docs/ removes it from the prompt surface: the old path decides."""
    raw = ":100644 100644 aaa bbb R100\told/notes.md\tnew/app.py"
    assert lane_mod._entries(raw) == [("new/app.py", "100644", False),
                                      ("old/notes.md", "100644", True)]


def test_a_copy_classifies_only_the_new_path():
    """A copy leaves the original where it was, so nothing stops being loaded."""
    raw = ":100644 100644 aaa bbb C86\tsrc/app.py\tdocs/app.txt"
    assert lane_mod._entries(raw) == [("docs/app.txt", "100644", False)]


def test_entries_keeps_spaces_and_modes():
    raw = ":100644 100644 aaa bbb M\tmy dir/a b.md"
    assert lane_mod._entries(raw) == [("my dir/a b.md", "100644", False)]


def test_a_line_separator_inside_a_path_does_not_cut_the_entry():
    """git leaves U+2028 unquoted; splitting on it once turned a renamed .py into "docs/uni"."""
    raw = ":100644 100644 aaa bbb R100\tdocs/uni\u2028.md\tdocs/x.py"
    entries = lane_mod._entries(raw)
    assert [e[0] for e in entries] == ["docs/x.py", "docs/uni\u2028.md"]
    assert lane_mod.lane([lane_mod.classify(p, m) for p, m, _ in entries]) == "review"

    raw = ":100644 100644 aaa bbb M\tdocs/app\u2028.py"
    assert [e[0] for e in lane_mod._entries(raw)] == ["docs/app\u2028.py"]


def test_a_renamed_symlink_keeps_its_own_mode():
    raw = ":120000 120000 aaa bbb R100\told/link\tnew/link"
    assert lane_mod._entries(raw) == [("new/link", "120000", False),
                                      ("old/link", "120000", True)]


NULL_SHA = "0" * 40


def _lane_of_raw(raw):
    return lane_mod.lane([lane_mod.classify(p, m) for p, m, _ in lane_mod._entries(raw)])


def test_a_delete_is_judged_by_what_the_file_was():
    """The new mode of a deletion is all zeros, so the path alone would decide: docs/ is inert."""
    raw = f":160000 000000 aaa {NULL_SHA} D\tdocs/vendor"
    assert lane_mod._entries(raw) == [("docs/vendor", "160000", False)]
    assert _lane_of_raw(raw) == "review"


def test_an_unmerged_entry_is_judged_by_what_the_file_was():
    """git prints an unmerged entry with a zero new mode; the index it belongs to cannot be committed."""
    raw = f":160000 000000 aaa {NULL_SHA} U\tdocs/vendor"
    assert lane_mod._entries(raw) == [("docs/vendor", "160000", False)]


def test_a_type_change_is_judged_by_both_modes():
    raw = ":100644 120000 aaa bbb T\tsrc/app.py"
    assert lane_mod._entries(raw) == [("src/app.py", "100644", False),
                                      ("src/app.py", "120000", False)]
    assert _lane_of_raw(raw) == "review"


def test_a_type_change_is_reported_once_with_the_class_that_reaches_furthest(monkeypatch, capsys):
    """As a file, "prompts" matches no rule; as a link it stands for an instruction directory."""
    monkeypatch.setattr(lane_mod, "entries_for",
                        lambda sha="", repo="": lane_mod._entries(":100644 120000 aaa bbb T\tprompts"))
    assert lane_mod.main([]) == 0
    out = capsys.readouterr().out
    assert "lane: review" in out
    assert out.count("prompts") == 1 and "instruction" in out
    assert lane_mod.main(["--json"]) == 0
    assert capsys.readouterr().out.count('"path": "prompts"') == 1


@pytest.mark.parametrize("raw,expected", [
    (":100644 120000 aaa bbb T\tsrc/app.py", "review"),                   # a Python file becomes a symlink
    (f":160000 000000 aaa {NULL_SHA} D\tdocs/vendor", "review"),         # a submodule is removed under docs/
    (":120000 120000 aaa bbb M\t.claude/skills", "review"),              # the skills link is retargeted
    (":100644 100644 aaa bbb R100\tsrc/app.py\tdocs/app.py", "review"),  # a Python file is moved into docs/
    (":120000 120000 aaa bbb M\tdocs/skills", "skip"),                   # a link standing for a folder of documentation
    (f":100644 000000 aaa {NULL_SHA} D\tdocs/overview.md", "skip"),      # a document is removed
])
def test_a_change_of_type_cannot_land_in_skip(raw, expected):
    assert _lane_of_raw(raw) == expected


def _git_repo(tmp_path, monkeypatch):
    """An empty committed repository, with the global git configuration kept out of the way."""
    if not shutil.which("git"):
        pytest.skip("git is not installed")
    # a global commit.gpgsign or diff.renames=false would change what these tests exercise
    monkeypatch.setenv("GIT_CONFIG_COUNT", "2")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "commit.gpgsign")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "false")
    monkeypatch.setenv("GIT_CONFIG_KEY_1", "diff.renames")
    monkeypatch.setenv("GIT_CONFIG_VALUE_1", "true")
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    author = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")

    def git(*args, stdin=None):
        return subprocess.run(("git", *author, *args), cwd=repo, check=True, input=stdin,
                              capture_output=True, text=True).stdout

    git("init", "-q")
    return repo, git


def _stage_index_entry(git, mode, path, text):
    """Put a symlink (120000) or a gitlink (160000) into the index without touching the file
    system, so the test needs no privilege to create a link and runs on any platform."""
    blob = git("hash-object", "-w", "--stdin", stdin=text).strip()
    git("update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}")
    return blob


@pytest.mark.parametrize("old,new,expected", [
    ("docs/overview.md", "canonical/agents/pm.md", "review"),
    ("canonical/principles/memory/security.md", "docs/retired/security.md", "review"),
    ("src/app.py", "docs/app.txt", "review"),
    ("docs/a.md", "docs/b.md", "skip"),
])
def test_lane_of_a_rename(old, new, expected):
    raw = f":100644 100644 aaa bbb R100\t{old}\t{new}"
    classes = [lane_mod.classify(p, m) for p, m, _ in lane_mod._entries(raw)]
    assert lane_mod.lane(classes) == expected


def test_repo_reads_the_index_of_that_repository_not_of_the_current_directory(tmp_path, monkeypatch, capsys):
    """An agent that runs the script where it sits, not where it staged, reads someone else's index."""
    staged, git_staged = _git_repo(tmp_path / "staged", monkeypatch)
    _stage_index_entry(git_staged, "120000", ".claude/skills", "../.agents/skills")
    elsewhere, git_elsewhere = _git_repo(tmp_path / "elsewhere", monkeypatch)
    (elsewhere / "docs").mkdir()
    (elsewhere / "docs/a.md").write_text("a\n", encoding="utf-8")
    git_elsewhere("add", "-A")

    monkeypatch.chdir(elsewhere)
    assert lane_mod.main([]) == 0
    assert "lane: skip" in capsys.readouterr().out          # the index of the current directory
    assert lane_mod.main(["--repo", str(staged)]) == 0
    assert "lane: review" in capsys.readouterr().out        # the index that was meant


def test_a_repo_that_cannot_be_read_stops_with_a_message(tmp_path, monkeypatch, capsys):
    """A wrong path is a wrong answer waiting to happen: never a traceback, never another index."""
    monkeypatch.setenv("LC_ALL", "C")
    # Git looks for `.git` in every parent directory. When pytest's temporary root lies inside a
    # repository (`--basetemp` under it), the plain directory below would be read as that
    # repository's working tree and the script would classify its index instead of stopping.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    missing = tmp_path / "nowhere"
    with pytest.raises(SystemExit) as raised:
        lane_mod.main(["--repo", str(missing)])
    assert str(missing) in str(raised.value) and "Traceback" not in str(raised.value)
    assert capsys.readouterr().out == ""

    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(SystemExit) as raised:
        lane_mod.main(["--repo", str(plain)])
    assert "not a git repository" in str(raised.value)
    assert capsys.readouterr().out == ""


def test_a_failed_git_command_stops_with_its_first_error_line(monkeypatch, capsys):
    """git follows its `fatal:` line with two lines of advice; the first line is the reason."""

    class Failed:
        returncode = 128
        stdout = ""
        stderr = ("fatal: loose object is corrupt\n"
                  "hint: run git fsck\n"
                  "hint: or restore the repository\n")

    monkeypatch.setattr(lane_mod.subprocess, "run", lambda *args, **kwargs: Failed())
    with pytest.raises(SystemExit) as raised:
        lane_mod.main([])
    assert str(raised.value) == "fatal: loose object is corrupt"
    assert capsys.readouterr().out == ""


def test_a_commit_argument_that_is_not_a_commit_is_refused(tmp_path, monkeypatch, capsys):
    """`git show` of a blob prints its text, and a line of that text can look like a raw entry."""
    repo, git = _git_repo(tmp_path, monkeypatch)
    blob = git("hash-object", "-w", "--stdin", stdin=": a b c\n").strip()
    with pytest.raises(SystemExit) as raised:
        lane_mod.main(["--commit", blob, "--repo", str(repo)])
    assert str(raised.value) == f"{blob} is a blob, not a commit"

    with pytest.raises(SystemExit) as raised:
        lane_mod.main(["--commit", "deadbeef", "--repo", str(repo)])
    assert str(raised.value).startswith("fatal: Not a valid object name") and "\n" not in str(raised.value)
    assert capsys.readouterr().out == ""


def test_a_repo_with_a_commit_reads_that_repository_s_history(tmp_path, monkeypatch, capsys):
    repo, git = _git_repo(tmp_path / "repo", monkeypatch)
    (repo / "docs").mkdir()
    (repo / "docs/a.md").write_text("a\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    git("add", "app.py")
    git("commit", "-q", "-m", "code")

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert lane_mod.main(["--commit", "HEAD", "--repo", str(repo)]) == 0
    out = capsys.readouterr().out
    assert "lane: review" in out and "app.py" in out and "docs/a.md" not in out


def test_against_real_git_a_merge_is_judged_by_what_it_brought(tmp_path, monkeypatch, capsys):
    """A merge's default listing shows only the paths that differ from every parent, so a merge
    that brings code would read as an empty commit."""
    repo, git = _git_repo(tmp_path, monkeypatch)
    (repo / "docs").mkdir()
    (repo / "docs/a.md").write_text("a\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    base = git("rev-parse", "--abbrev-ref", "HEAD").strip()
    git("checkout", "-q", "-b", "topic")
    (repo / "feature.py").write_text("x = 1\n", encoding="utf-8")
    git("add", "feature.py")
    git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},vendor/lib")
    git("commit", "-q", "-m", "topic")
    git("checkout", "-q", base)
    (repo / "docs/b.md").write_text("b\n", encoding="utf-8")
    git("add", "docs/b.md")
    git("commit", "-q", "-m", "base")
    git("merge", "-q", "--no-ff", "-m", "merge topic", "topic")

    monkeypatch.chdir(repo)
    assert lane_mod.main(["--commit", "HEAD"]) == 0
    out = capsys.readouterr().out
    assert "lane: review" in out
    assert "code" in out and "feature.py" in out
    assert "config" in out and "vendor/lib" in out
    assert "docs/b.md" not in out                    # the merge brought none of the base side


def test_against_real_git_a_rule_file_moved_into_docs_is_reviewed(tmp_path, monkeypatch, capsys):
    """Parse what git actually prints, not a hand-written line: rename detection and the
    raw format both belong to git."""
    repo, git = _git_repo(tmp_path, monkeypatch)
    rule = repo / "canonical/principles/memory/security.md"
    rule.parent.mkdir(parents=True)
    rule.write_text("# Security\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    (repo / "docs/retired").mkdir(parents=True)
    git("mv", "canonical/principles/memory/security.md", "docs/retired/security.md")

    monkeypatch.chdir(repo)
    assert lane_mod.main([]) == 0
    out = capsys.readouterr().out
    assert "lane: review" in out
    # only a real R line carries the marker; a delete + add pair does not
    assert "canonical/principles/memory/security.md   (moved away)" in out


def test_against_real_git_a_retargeted_skills_link_is_reviewed(tmp_path, monkeypatch, capsys):
    """What git prints for this repository's own ".claude/skills" link when its target changes."""
    repo, git = _git_repo(tmp_path, monkeypatch)
    _stage_index_entry(git, "120000", ".claude/skills", "../.agents/skills")
    git("commit", "-q", "-m", "init")
    _stage_index_entry(git, "120000", ".claude/skills", "../elsewhere/skills")

    monkeypatch.chdir(repo)
    assert lane_mod.main([]) == 0
    out = capsys.readouterr().out
    assert "lane: review" in out
    assert "instruction" in out and ".claude/skills" in out


def test_against_real_git_a_file_turned_into_a_symlink_is_reviewed(tmp_path, monkeypatch, capsys):
    repo, git = _git_repo(tmp_path, monkeypatch)
    (repo / "src").mkdir()
    (repo / "src/app.py").write_text("print('hi')\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    _stage_index_entry(git, "120000", "src/app.py", "../lib/real.py")

    monkeypatch.chdir(repo)
    assert lane_mod.main([]) == 0
    out = capsys.readouterr().out
    assert "lane: review" in out
    assert out.count("src/app.py") == 1 and "code" in out


def test_against_real_git_a_removed_submodule_is_reviewed(tmp_path, monkeypatch, capsys):
    """A gitlink under docs/ would read as a document once its new mode is all zeros."""
    repo, git = _git_repo(tmp_path, monkeypatch)
    git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},docs/vendor")
    git("commit", "-q", "-m", "init")
    git("rm", "-q", "--cached", "docs/vendor")

    monkeypatch.chdir(repo)
    assert lane_mod.main([]) == 0
    out = capsys.readouterr().out
    assert "lane: review" in out
    assert "config" in out and "docs/vendor" in out


def test_cli_json_output(monkeypatch, capsys):
    monkeypatch.setattr(lane_mod, "entries_for",
                        lambda sha="", repo="": [("a.md", "", False), ("b.py", "", False)])
    assert lane_mod.main(["--json"]) == 0
    assert '"lane": "review"' in capsys.readouterr().out


def test_cli_ask_names_the_unrecognised_files(monkeypatch, capsys):
    monkeypatch.setattr(lane_mod, "entries_for", lambda sha="", repo="": [("deck.xyz", "", False)])
    assert lane_mod.main([]) == 0
    out = capsys.readouterr().out
    assert "lane: ask" in out and "deck.xyz" in out


def test_cli_marks_the_source_of_a_rename(monkeypatch, capsys):
    """The old path is not a staged file: say so, or the per-file reasoning reads as a mistake."""
    monkeypatch.setattr(lane_mod, "entries_for", lambda sha="", repo="": [
        ("docs/retired/security.md", "100644", False),
        ("canonical/principles/memory/security.md", "100644", True)])
    assert lane_mod.main([]) == 0
    out = capsys.readouterr().out
    assert "lane: review" in out and "moved away" in out
    assert lane_mod.main(["--json"]) == 0
    assert '"moved_away": true' in capsys.readouterr().out


def test_quality_assurance_no_longer_counts_files():
    """Guard the prose: the file-count criterion must not creep back in."""
    offenders = []
    for path in (REPO / "canonical").rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        for needle in ("more than 3 files", ">3 files", "> 3 files"):
            if needle in text:
                offenders.append(f"{path.relative_to(REPO)}: {needle}")
    assert not offenders, offenders


def test_gate_documents_point_at_the_classifier():
    for rel in ("canonical/principles/memory/quality-assurance.md",
                "canonical/commands/user/commit.md"):
        text = (REPO / rel).read_text(encoding="utf-8")
        assert "commit-lane.py" in text, rel
