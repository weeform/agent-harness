"""Static checks on canonical instruction text — errors that render successfully.

The command-reference design (DESIGN.md §10.3, "命令引用") asks for two checks:

1. **Command identity.** Commands live in one namespace and are spelled one way: a canonical
   `/user:<id>` names the file `canonical/commands/user/<id>.md`, and an id is lowercase
   letters, digits and hyphens. One namespace, because DeepSeek Harness drops it: a second one
   would meet the first under the same name there. Both sides of the rule are checked, since
   the projection runs for every markdown asset.

   - A reference that is no command ships on every agent: an id without that file, a namespace
     other than `user` (`/admin:x`) or spelled in another case (`/User:commit`), and `/user:`
     followed by anything that is not a clean id — `/user:.hidden`, `/user:my_cmd`,
     `/user:commit.md`. The projection takes a lowercase namespace and, after the colon, an id
     and nothing more: it skips what does not start as one, and of `/user:my_cmd` rewrites
     `/user:my` alone. Punctuation after the id is prose (`/user:x?`); an uppercase word or an
     underscore glued on, or `.` with a letter or digit, is a misspelt reference. A `<…>` placeholder such as `/user:<id>` is
     documentation and is left alone.
   - A command file the rule does not spell does not answer to `/user:<stem>` on every agent.
     One outside `canonical/commands/user/` is still built — as `commands/<stem>.md` on Claude
     Code, OpenCode and Codex CLI, as a skill on DeepSeek Harness — and the reference meets it
     on DeepSeek Harness only, which drops the namespace. The mismatch Codex found
     (2026-12-26): a file at `canonical/commands/x.md` with a reference to `/user:x` built
     cleanly. One whose stem is not an id is refused here first; the renderer would refuse it
     as well, for DeepSeek Harness, whose skill names must be kebab-case.
2. **Dead instruction.** Text the model reads as instructions — the entry, the memory modules,
   the role agents, the skills — must not tell it to run a user-only command: the model has no
   way to invoke it, so the sentence has to ask the user instead. On OpenCode and Codex CLI the
   model cannot start a command at all; the entry's agent block for those two lets it carry out
   an ordered command from the command's file, and leaves a command the text only names to the
   user. That split leans on what the always-on text orders: every command it orders the model
   to run must be one the model may run. This check refuses the orders it recognises; a sentence
   that names the user ("If the user asks, run …") is not examined, so the property itself is
   held by a test in `tests/test_lint.py` — for the orders either of them recognises, an
   imperative verb aimed at the command. An order in another form ("commit via `/user:x`")
   passes both.

Both render without a complaint, which is why they are checked here: `build` refuses on them
and `doctor` reports them — a reference with its file and line, a command file by its path.

The second check refuses only what is unambiguously an order, because a false positive blocks
the build: an imperative verb whose object is the command ("run `/user:x`", "use /user:x"), in
a sentence that names no user, asking or suggestion. A negation anywhere earlier in the same
sentence marks a prohibition and is never refused; a semicolon ends its reach, a colon does not
("Never do the following: …"), and a lead-in ending in a colon governs the list below it. The
cost of that choice is a blind spot in the other direction: "It cannot be skipped: run …" and
"Not only run …" pass.
"""

from __future__ import annotations

import re
from pathlib import Path

from harness.document import COMMAND_REF_RE

__all__ = ["GLUED", "misplaced_commands", "unknown_command_refs", "user_only_imperatives"]

COMMAND_NAMESPACE = "user"
# An id as the reference grammar spells it (document.COMMAND_REF_RE): lowercase letters, digits
# and hyphens. Anything else after `/user:` is neither projected nor a command.
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
ID_PREFIX_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
# What after that id makes the text a misspelt reference — the boundary `doctor.py` also reads
# when it keeps command syntax out of skills and support assets. After a whole id, three
# followers make the text misspelt: an uppercase letter or an underscore glued on
# (`checkContext`, `my_cmd`), or `.` with a letter or digit (`commit.md`). Everything else is a
# mark or prose, not part of the name: `/user:x?`, `/user:x**` and `/user:x）`.
GLUED = r"[A-Za-z0-9_]|\.[A-Za-z0-9]"
GLUED_RE = re.compile(GLUED)
# What is not quoted at the end of a token in a message: trailing marks, a sentence period or a
# full-width one — the message names the text, not the sentence around it.
TRAILING_MARKS_RE = re.compile(r"[^\w]+\Z")
# A command reference as spelled, whatever follows the colon, so that a misspelt reference is
# judged the way a misspelt command file is. The namespace may start with a digit, as in the
# projection's grammar. Not behind a letter, digit, `_` or `/`: `host/user:profile` and
# `input/output:mode` are not references. The token stops at whitespace, a quote, a closing
# bracket and at `/ , ; | >`. The slash matters: prose that separates clauses with nothing
# ASCII — Chinese, for one — would otherwise let a first reference swallow the next.
COMMAND_LIKE_RE = re.compile(r"(?<![A-Za-z0-9_/])/([A-Za-z0-9][A-Za-z0-9-]*):([^\s`'\")\]}/>,;|]+)")
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---(?:\n|\Z)", re.S)
KEY_VALUE_RE = re.compile(r"^([A-Za-z-]+):\s*(\S+)\s*$", re.M)
# An order: an imperative verb followed by whitespace, then the command — past a determiner or
# the word "command". Words that are nouns as often as verbs ("trigger: `/user:x` writes …")
# and a verb before a colon are left out on purpose.
IMPERATIVE_RE = re.compile(
    r"\b(?:run|execute|invoke|call|use|start|enter|type|launch)\s+"
    r"(?:(?:the|a|an|this|that|your)\s+)*(?:command\s+|workflow\s+)?`?/user:([a-z0-9-]+)", re.I)
# A word that names the user, or an act of asking: `user-only` and `user-profile` do not.
ADDRESSEE_RE = re.compile(r"(?<![\w-])(?:user|asked|asks|ask|suggests|suggest|offers|offer)(?![\w-])", re.I)
NEGATION_RE = re.compile(r"\b(?:no|not|never|nothing|none|neither|nor|don['’]t|cannot|can['’]t|won['’]t"
                         r"|shouldn['’]t|mustn['’]t)\b", re.I)
SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")
SENTENCE_AT_EOL_RE = re.compile(r"[.!?]$")
CLAUSE_END_RE = re.compile(r";\s+")
# A list item or a table row opens its own sentence; a heading is one.
BLOCK_START_RE = re.compile(r"^(?:[-*+]\s|\d+[.)]\s|\|)")
HEADING_RE = re.compile(r"^#{1,6}\s")
FENCE_RE = re.compile(r"^\s{0,3}(?:`{3,}|~{3,})")
SLOT_RE = re.compile(r"\{\{[^}]*\}\}")
EMPHASIS_RE = re.compile(r"[*_]")
# "e.g." is not the end of a sentence.
ABBREV_RE = re.compile(r"\b(e\.g|i\.e|etc|vs|cf|incl)\.", re.I)


def _model_invocable(path: Path) -> bool:
    """False for `model-invocable: false` (or the older `disable-model-invocation: true`)."""
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
    for key, value in KEY_VALUE_RE.findall(match.group(1) if match else ""):
        if key == "model-invocable":
            return value.lower() != "false"
        if key == "disable-model-invocation":
            return value.lower() != "true"
    return True


def _commands(repo_root: Path) -> list:
    """The files a `/user:<id>` reference can name: `canonical/commands/user/<id>.md`."""
    root = repo_root / "canonical" / "commands" / COMMAND_NAMESPACE
    return sorted(p for p in root.glob("*.md") if p.is_file()) if root.is_dir() else []


def misplaced_commands(repo_root: Path) -> list:
    """`path: …` for every command file that the one rule for commands does not spell.

    A file outside `canonical/commands/user/` — compared as spelled, so `User/` on a
    case-insensitive file system is outside too — is still built: as `commands/<stem>.md` on
    Claude Code, OpenCode and Codex CLI, as a skill on DeepSeek Harness. `/user:<stem>` is then
    not its name on every agent: the two meet on DeepSeek Harness, which drops the namespace,
    and on no other agent. A file whose stem is not an id would be built under a name that is
    not spelled by a reference on every agent; the renderer refuses it as well, for DeepSeek
    Harness. A file whose name is `.MD` in another case is a command on Windows and invisible
    on a case-sensitive file system: one tree would build two ways.
    """
    root = repo_root / "canonical" / "commands"
    if not root.is_dir():
        return []
    hits = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_root).as_posix()
        if not path.name.endswith(".md"):
            if path.name.lower().endswith(".md"):
                hits.append(f"{rel}: not a .md file as spelled — built as a command on Windows, "
                            "ignored on a case-sensitive file system")
            continue
        if path.relative_to(root).as_posix().rsplit("/", 1)[0] != COMMAND_NAMESPACE:
            hits.append(f"{rel}: a command lives at canonical/commands/{COMMAND_NAMESPACE}/<id>.md — "
                        f"built from there, /user:<stem> is not its name on every agent")
        elif not ID_RE.match(path.stem):
            hits.append(f"{rel}: its stem is not an id — an id is lowercase letters, digits and "
                        "hyphens — and /user:<stem> is not its name on every agent")
    return hits


def _markdown_files(repo_root: Path, subdirs) -> list:
    files = []
    for sub in subdirs:
        base = repo_root / "canonical" / sub
        if base.is_dir():
            files.extend(sorted(p for p in base.rglob("*.md") if p.is_file()))
    return files


def unknown_command_refs(repo_root: Path) -> list:
    """`path:line: …` for every command-like reference in markdown that is no command."""
    repo_root = Path(repo_root)
    known = {p.stem for p in _commands(repo_root)}
    hits = []
    for path in _markdown_files(repo_root, ("",)):
        rel = path.relative_to(repo_root).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            for match in COMMAND_LIKE_RE.finditer(line):
                namespace, token = match.group(1), match.group(2)
                shown = TRAILING_MARKS_RE.sub("", match.group(0)) or match.group(0)
                if namespace != COMMAND_NAMESPACE:
                    spelled = "the namespace is spelled `user`" if namespace.lower() == COMMAND_NAMESPACE \
                        else f"a command lives only in the {COMMAND_NAMESPACE}/ namespace, as /user:<id>"
                    hits.append(f"{rel}:{lineno}: `{shown}` names no command — {spelled}")
                    continue
                if token.startswith("<"):
                    continue  # `/user:<id>`: a placeholder in documentation, not a reference
                id_ = ID_PREFIX_RE.match(token)
                if not id_ or GLUED_RE.match(token[id_.end():]):
                    hits.append(f"{rel}:{lineno}: `{shown}` is not a command reference — "
                                "an id is lowercase letters, digits and hyphens; at most the id at its "
                                "start is projected, so it names no command on any agent")
                elif id_.group() not in known:
                    hits.append(f"{rel}:{lineno}: /{namespace}:{id_.group()} names no command — there "
                                f"is no canonical/commands/{namespace}/{id_.group()}.md")
    return hits


def _prose_lines(text: str):
    """(line number, stripped text) for prose lines — fenced code is an example, not an order."""
    fenced = False
    for lineno, line in enumerate(text.split("\n"), 1):
        if FENCE_RE.match(line):
            fenced = not fenced
        elif not fenced:
            yield lineno, line.strip()


def _paragraphs(lines):
    paragraph = []
    for lineno, text in lines:
        if text:
            paragraph.append((lineno, text))
        elif paragraph:
            yield paragraph
            paragraph = []
    if paragraph:
        yield paragraph


def _sentences(paragraph):
    """Split a paragraph into sentences; each is the list of its (line number, text) pieces.

    A sentence may run across a soft-wrapped line, but a list item, a table row or a heading
    always opens its own: otherwise one mention of the user would exempt every unpunctuated
    order below it. Emphasis markers are removed from the pieces, so "**Run** `…`" is an order.
    """
    pieces = []
    for lineno, raw in paragraph:
        if pieces and BLOCK_START_RE.match(raw):
            yield pieces
            pieces = []
        text = ABBREV_RE.sub(r"\1", EMPHASIS_RE.sub("", raw))
        pos = 0
        for end in SENTENCE_END_RE.finditer(text):
            pieces.append((lineno, text[pos:end.start()]))
            yield pieces
            pieces, pos = [], end.end()
        pieces.append((lineno, text[pos:]))
        if SENTENCE_AT_EOL_RE.search(text) or HEADING_RE.match(raw):
            yield pieces
            pieces = []
    if pieces:
        yield pieces


def _line_of(pieces, offset: int) -> int:
    """The source line of a character offset in a sentence built from its pieces."""
    used = 0
    for lineno, text in pieces:
        if offset <= used + len(text):
            return lineno
        used += len(text) + 1
    return pieces[-1][0]


def _lead_in(paragraph) -> str:
    """The clause that governs the list after a paragraph ending in a colon: "Do not:", "Ask the user first, then:"."""
    last = paragraph[-1][1].rstrip()
    if not last.endswith(":"):
        return ""
    closing = [part for part in SENTENCE_END_RE.split(ABBREV_RE.sub(r"\1", last)[:-1]) if part.strip()]
    return closing[-1].strip() if closing else ""


def _prohibited(context: str) -> bool:
    """Whether a negation stands between the start of the sentence and the verb."""
    clause = CLAUSE_END_RE.split(SLOT_RE.sub("", context))[-1]
    return bool(NEGATION_RE.search(clause))


def user_only_imperatives(repo_root: Path) -> list:
    """`path:line: …` for every model-facing sentence that orders a user-only command.

    Command bodies are out of scope on purpose: they mix model-facing steps with lines
    addressed to the user ("Run: /user:commit"), and the same rule there would flag most
    of them.
    """
    repo_root = Path(repo_root)
    user_only = {p.stem for p in _commands(repo_root) if not _model_invocable(p)}
    hits = []
    for path in _markdown_files(repo_root, ("principles", "agents", "skills")):
        rel = path.relative_to(repo_root).as_posix()
        lead = ""
        for paragraph in _paragraphs(_prose_lines(path.read_text(encoding="utf-8"))):
            for pieces in _sentences(paragraph):
                sentence = " ".join(text for _, text in pieces)
                for match in IMPERATIVE_RE.finditer(sentence):
                    if match.group(1) not in user_only:
                        continue
                    # the `/user:` namespace is not a mention of the user, and neither is a slot
                    context = f"{lead} {sentence}".strip()
                    words = SLOT_RE.sub("", COMMAND_REF_RE.sub("", context))
                    if ADDRESSEE_RE.search(words) or _prohibited(f"{lead} {sentence[:match.start()]}"):
                        continue
                    hits.append(f"{rel}:{_line_of(pieces, match.start())}: the model cannot run "
                                f"the user-only /user:{match.group(1)} — ask the user to run it")
            lead = _lead_in(paragraph)
    return hits
