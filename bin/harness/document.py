"""Content layer (L0) — parse a markdown document into structure.

Read-only by design (D2): this module never writes files, never resolves slots to values,
and knows nothing about agents beyond "a conditional block may name one".

Nodes are a *view*; `Section.raw` is the source of truth for byte-exact reassembly.
Anchor directives (`<!-- section:id -->`) are parse metadata and are not part of `children`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator, Union

__all__ = [
    "Conditional",
    "Document",
    "DocumentError",
    "Fence",
    "Section",
    "SlotDecl",
    "SlotRef",
    "Text",
    "parse_document",
]

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
ANCHOR_SUFFIX_RE = re.compile(r"\s*\{#([A-Za-z0-9_-]+)\}\s*$")
ANCHOR_COMMENT_RE = re.compile(r"^<!--\s*section:([A-Za-z0-9_-]+)\s*-->\s*$")
AGENT_OPEN_RE = re.compile(r"^<!--\s*agent:([A-Za-z0-9_-]+)\s*-->\s*$")
AGENT_CLOSE_RE = re.compile(r"^<!--\s*/agent\s*-->\s*$")
AGENT_NEAR_MISS_RE = re.compile(r"^\s*<!--\s*/?\s*agent\b")
COMMAND_REF_RE = re.compile(r"(?<![A-Za-z0-9_/])/([a-z0-9][a-z0-9-]*:[a-z0-9][a-z0-9-]*)")
REF_RE = re.compile(r"\{\{ref:([A-Za-z0-9._/-]+)\}\}")
ENV_RE = re.compile(r"\{\{env:([A-Z][A-Z0-9_]*)\}\}")
HOME_RE = re.compile(r"\{\{home\}\}")
FENCE_OPEN_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
SLUG_STRIP_RE = re.compile(r"[^a-z0-9]+")
SLOT_KINDS = ("scalar", "function")


class DocumentError(Exception):
    """Malformed source, always reported with a location."""


@dataclass(frozen=True)
class Text:
    raw: str


@dataclass(frozen=True)
class SlotRef:
    """A slot occurrence in the body: the name is the slot, the value its argument."""

    name: str
    value: str
    raw: str


@dataclass(frozen=True)
class Conditional:
    agents: frozenset
    children: tuple
    raw: str


@dataclass(frozen=True)
class Fence:
    info: str
    children: tuple
    raw: str
    opening: str = ""
    closing: str = ""


Node = Union[Text, SlotRef, Conditional, Fence]


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    level: int
    raw: str
    children: tuple
    heading_raw: str = ""

    def to_text(self) -> str:
        return self.raw


@dataclass(frozen=True)
class SlotDecl:
    name: str
    kind: str
    required: bool


@dataclass(frozen=True)
class Document:
    path: str
    frontmatter_raw: str
    frontmatter: tuple
    sections: tuple
    slots: tuple

    def to_text(self) -> str:
        return self.frontmatter_raw + "".join(s.to_text() for s in self.sections)

    def iter_nodes(self) -> Iterator[Node]:
        def walk(nodes):
            for n in nodes:
                yield n
                if isinstance(n, (Conditional, Fence)):
                    yield from walk(n.children)

        for s in self.sections:
            yield from walk(s.children)

    def slot_refs(self) -> list:
        return [n for n in self.iter_nodes() if isinstance(n, SlotRef)]


# --------------------------------------------------------------------------- #
# slicing helpers
# --------------------------------------------------------------------------- #


def _split_frontmatter(text: str) -> tuple:
    if not text.startswith("---\n"):
        return "", text
    end = text.find("\n---", 3)
    if end < 0:
        raise DocumentError("frontmatter opened but never closed")
    close = text.find("\n", end + 1)
    if close < 0:
        raise DocumentError("frontmatter closing fence must be followed by a newline")
    return text[: close + 1], text[close + 1 :]


def _frontmatter_pairs(raw: str) -> tuple:
    if not raw:
        return ()
    body = raw.split("\n", 1)[1]
    body = body.rsplit("\n---", 1)[0]
    pairs = []
    for line in body.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1].isspace():  # nested YAML belongs to the key above; pairs are top-level only
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise DocumentError(f"frontmatter line without ':' — {line!r}")
        pairs.append((key.strip(), value.strip()))
    return tuple(pairs)


def _slot_decls(raw: str) -> tuple:
    if not raw:
        return ()
    try:
        import yaml
    except ImportError:  # pragma: no cover - PyYAML is a doctor prerequisite
        return ()
    body = raw.split("\n", 1)[1].rsplit("\n---", 1)[0]
    try:
        data = yaml.safe_load(body) or {}
    except Exception as exc:  # noqa: BLE001 - surface as a document error
        raise DocumentError(f"frontmatter is not valid YAML: {exc}") from exc
    block = data.get("slots") or {}
    if not isinstance(block, dict):
        raise DocumentError("frontmatter 'slots' must be a mapping of name -> {kind, required}")
    decls = []
    for name, spec in block.items():
        spec = spec or {}
        kind = str(spec.get("kind", "scalar"))
        if kind not in SLOT_KINDS:
            raise DocumentError(f"unknown slot kind {kind!r} for slot {name!r}")
        decls.append(SlotDecl(str(name), kind, bool(spec.get("required", False))))
    return tuple(decls)


def _slug(title: str) -> str:
    """ASCII slug; empty when the title has no ASCII alphanumerics (e.g. Chinese headings)."""
    return SLUG_STRIP_RE.sub("-", title.strip().lower()).strip("-")


def _split_sections(body: str) -> list:
    """Split on headings outside fences and outside conditional blocks."""
    chunks = []
    cur, fence, cond_depth = [], None, 0
    for line in body.splitlines(keepends=True):
        stripped = line.strip()
        if fence is None and (m := FENCE_OPEN_RE.match(line)):
            fence = m.group(1)
            cur.append(line)
            continue
        if fence is not None:
            if stripped.startswith(fence):
                fence = None
            cur.append(line)
            continue
        if AGENT_OPEN_RE.match(line):
            cond_depth += 1
        elif AGENT_CLOSE_RE.match(line) and cond_depth:
            cond_depth -= 1
        elif cond_depth == 0 and HEADING_RE.match(line):
            if cur:
                chunks.append("".join(cur))
            cur = [line]
            continue
        cur.append(line)
    if cur:
        chunks.append("".join(cur))
    return chunks


# --------------------------------------------------------------------------- #
# node parsing
# --------------------------------------------------------------------------- #


def _inline_text(raw: str) -> list:
    """Split a text run into Text / SlotRef nodes on command references and `{{ref:...}}`."""
    spans = [(m.start(), m.end(), "command_ref", m.group(1)) for m in COMMAND_REF_RE.finditer(raw)]
    spans += [(m.start(), m.end(), "ref", m.group(1)) for m in REF_RE.finditer(raw)]
    spans += [(m.start(), m.end(), "env", m.group(1)) for m in ENV_RE.finditer(raw)]
    spans += [(m.start(), m.end(), "home", "") for m in HOME_RE.finditer(raw)]
    spans.sort()
    nodes, pos = [], 0
    for start, end, name, value in spans:
        if start > pos:
            nodes.append(Text(raw[pos:start]))
        nodes.append(SlotRef(name, value, raw[start:end]))
        pos = end
    if pos < len(raw):
        nodes.append(Text(raw[pos:]))
    return nodes


def _parse_nodes(lines: list, origin: str, base_line: int, allow_conditional: bool) -> list:
    nodes: list = []
    buf: list = []
    i = 0

    def flush() -> None:
        if buf:
            nodes.extend(_inline_text("".join(buf)))
            buf.clear()

    while i < len(lines):
        line = lines[i]
        lineno = base_line + i
        if allow_conditional and AGENT_OPEN_RE.match(line):
            flush()
            name = AGENT_OPEN_RE.match(line).group(1)
            depth, j = 1, i + 1
            while j < len(lines):
                if AGENT_OPEN_RE.match(lines[j]):
                    raise DocumentError(
                        f"{origin}:{base_line + j}: nested agent block inside {name!r} not supported"
                    )
                if AGENT_CLOSE_RE.match(lines[j]):
                    depth -= 1
                    break
                j += 1
            if depth:
                raise DocumentError(f"{origin}:{lineno}: unclosed agent block {name!r}")
            inner = _parse_nodes(lines[i + 1 : j], origin, base_line + i + 1, allow_conditional=False)
            nodes.append(Conditional(frozenset([name]), tuple(inner), "".join(lines[i : j + 1])))
            i = j + 1
            continue
        if allow_conditional and AGENT_CLOSE_RE.match(line):
            raise DocumentError(f"{origin}:{lineno}: closing marker without opening block")
        if allow_conditional and AGENT_NEAR_MISS_RE.match(line):
            raise DocumentError(
                f"{origin}:{lineno}: near-miss agent marker (must be line-exact, e.g. '<!-- agent:claude -->'): "
                f"{line.strip()!r}"
            )
        if m := FENCE_OPEN_RE.match(line):
            flush()
            fence = m.group(1)
            info = m.group(2).strip()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith(fence):
                j += 1
            inner = _parse_nodes(lines[i + 1 : j], origin, base_line + i + 1, allow_conditional=False)
            opening = lines[i]
            closing = lines[j] if j < len(lines) else ""
            nodes.append(Fence(info, tuple(inner), "".join(lines[i : j + 1]), opening, closing))
            i = j + 1
            continue
        buf.append(line)
        i += 1
    flush()
    return nodes


def parse_document(text: str, path: str = "", strict_slots: bool = False) -> Document:
    """Parse into structure. `strict_slots` rejects undeclared slot references."""
    origin = path or "<text>"
    frontmatter_raw, body = _split_frontmatter(text)
    pairs = _frontmatter_pairs(frontmatter_raw)
    slots = _slot_decls(frontmatter_raw)

    sections = []
    seen: dict = {}
    body_lines = body.splitlines(keepends=True)
    line_cursor = 1
    for chunk in _split_sections(body):
        lines = chunk.splitlines(keepends=True)
        m = HEADING_RE.match(lines[0])
        if not m:
            if sections:
                raise DocumentError(f"{origin}:{line_cursor}: section does not start with a heading")
            # text before the first heading: a legitimate preamble, kept as its own section
            children = _parse_nodes(lines, origin, line_cursor, allow_conditional=True)
            sections.append(Section("preamble", "", 0, chunk, tuple(children), ""))
            line_cursor += len(lines)
            continue
        level, title = len(m.group(1)), m.group(2).strip()
        rest = lines[1:]
        explicit = None
        if am := ANCHOR_SUFFIX_RE.search(title):
            explicit = am.group(1)
            title = title[: am.start()].rstrip()
        if rest and (cm := ANCHOR_COMMENT_RE.match(rest[0])):
            explicit = explicit or cm.group(1)
            rest = rest[1:]
        # 中文等非 ASCII 标题派生不出 slug → 位置兜底；被策略引用时仍需显式锚点（D5）
        sec_id = explicit or _slug(title) or f"section-{len(sections) + 1}"
        if sec_id in seen:
            raise DocumentError(
                f"{origin}:{line_cursor}: duplicate section id {sec_id!r} "
                f"(first at line {seen[sec_id]}) — add an explicit anchor"
            )
        seen[sec_id] = line_cursor
        children = _parse_nodes(rest, origin, line_cursor + 1, allow_conditional=True)
        sections.append(Section(sec_id, title, level, chunk, tuple(children), lines[0]))
        line_cursor += len(lines)

    doc = Document(path, frontmatter_raw, pairs, tuple(sections), slots)
    if strict_slots:
        declared = {d.name for d in slots}
        for ref in doc.slot_refs():
            if ref.name not in declared:
                raise DocumentError(
                    f"{origin}: undeclared slot {ref.name!r} used as {ref.raw!r} "
                    f"(declared: {sorted(declared) or 'none'})"
                )
    return doc
