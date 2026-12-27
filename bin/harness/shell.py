"""Agent dialect layer (L1) — `HarnessShell` and its three policies.

One class, two configured instances (D1): the shell is the ONLY place that knows an agent's
dialect. Content (`harness.document`) stays agent-agnostic; this module never reads files and
never decides what to deploy — it turns a `Document` into bytes.

Rules come from data (`adapter.yaml` via `shell_from_adapter`), not from `if agent == ...`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

from harness.document import COMMAND_REF_RE, ENV_RE, HOME_RE, REF_RE, Conditional, Document, Fence, SlotRef, Text

__all__ = [
    "AgentPolicy",
    "FrontmatterPolicy",
    "HarnessShell",
    "SectionMode",
    "ShellError",
    "SlotBindings",
    "shell_from_adapter",
]

BLANK_RUN_RE = re.compile(r"\n{3,}")
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")  # DSH skill identity grammar


class ShellError(Exception):
    """Dialect/slot problem that must fail the render (never emitted silently)."""


# --------------------------------------------------------------------------- #
# policies (data, no IO, no agent branches)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class FrontmatterPolicy:
    """Ordered, in-place key mapping — order must survive, or every file shows a fake diff.

    `add` appends adapter-owned constant keys after the mapped ones (DSH skills need
    `user-invocable`, which no canonical frontmatter carries). A mapped key always wins:
    injection never duplicates an authored value.
    """

    allow: frozenset
    rename: dict
    invert: frozenset
    default: str = "drop"  # "drop" | "keep"
    add: tuple = ()  # ordered (key, value) constants

    def _transform(self, key: str, value: str) -> tuple:
        target = self.rename.get(key, key)
        if target is None:
            return (None, value)  # explicit drop
        if key in self.invert:
            lowered = value.strip().lower()
            if lowered == "false":
                value = "true"
            elif lowered == "true":
                value = "false"
        return (target, value)

    def apply(self, pairs: Sequence[tuple]) -> list:
        out = []
        seen = set()
        for key, value in pairs:
            target, new_value = self._transform(key, value)
            if target is None:
                continue
            if target not in self.allow and self.default == "drop":
                continue
            out.append((target, new_value))
            seen.add(target)
        for key, value in self.add:
            if key in seen:
                continue
            out.append((key, value))
            seen.add(key)
        return out


@dataclass(frozen=True)
class SlotBindings:
    """Values/functions the shell supplies. A slot with no binding is a hard error (S7)."""

    command_ref: Optional[Callable[[str], str]] = None
    ref: Optional[Callable[[str], str]] = None
    env: Optional[Callable[[str], str]] = None
    home: Optional[Callable[[str], str]] = None

    def resolve(self, name: str, value: str) -> str:
        fn = getattr(self, name, None)
        if fn is None:
            raise ShellError(
                f"slot {name!r} has no binding for this agent "
                f"(occurrence: {name}:{value}) — declare it in the shell or fix the document"
            )
        return fn(value)


@dataclass(frozen=True)
class AgentPolicy:
    """Agent frontmatter is assembled, not mapped: canonical keeps identity, the overlay owns
    the adapter-specific keys (tools/model/mode), injected in overlay order."""

    drop: frozenset = frozenset({"model", "tools"})
    inject: tuple = ()  # ordered (key, resolved_value)


@dataclass(frozen=True)
class SectionMode:
    """How composite artifacts are assembled (the only thing that replaces `AGENTS_MD_TARGET`)."""

    kind: str = "none"  # "inline" | "import" | "none"
    template: str = ""
    separator: str = "\n\n---\n\n"


@dataclass(frozen=True)
class HarnessShell:
    agent: str
    frontmatter: FrontmatterPolicy
    bindings: SlotBindings
    sections: SectionMode = field(default_factory=SectionMode)
    agent_policy: AgentPolicy = field(default_factory=AgentPolicy)
    agent_frontmatter: Optional[FrontmatterPolicy] = None  # role-skill projection only

    def render_inline_text(self, text: str, *, include_command_refs: bool = False) -> str:
        """Render slot-like tokens inside an arbitrary text fragment.

        render_nodes already handles parsed SlotRef nodes for section bodies.
        This helper is for raw regions (frontmatter values, section headings).
        """
        if include_command_refs:
            text = COMMAND_REF_RE.sub(lambda m: self.bindings.resolve("command_ref", m.group(1)), text)
        text = REF_RE.sub(lambda m: self.bindings.resolve("ref", m.group(1)), text)
        text = ENV_RE.sub(lambda m: self.bindings.resolve("env", m.group(1)), text)
        return HOME_RE.sub(lambda m: self.bindings.resolve("home", ""), text)

    # -- pieces ------------------------------------------------------------ #

    def render_frontmatter(self, doc: Document) -> str:
        if not doc.frontmatter:
            return ""
        pairs = [(k, self.render_inline_text(v, include_command_refs=True))
                 for k, v in self.frontmatter.apply(doc.frontmatter)]
        if not pairs:
            return ""
        lines = "\n".join(f"{k}: {v}" for k, v in pairs)
        return f"---\n{lines}\n---\n"

    def render_nodes(self, nodes) -> str:
        out: list = []
        for node in nodes:
            if isinstance(node, Text):
                out.append(node.raw)
            elif isinstance(node, SlotRef):
                out.append(self.bindings.resolve(node.name, node.value))
            elif isinstance(node, Conditional):
                if self.agent not in node.agents:
                    continue
                kept = self.render_nodes(node.children).strip("\n")
                if not kept:
                    continue
                # 保留块与其前后内容之间恰好一个空行（对齐现有 filter_agent_blocks 的语义）
                if "".join(out) and not "".join(out).endswith("\n\n"):
                    out.append("\n")
                out.append(kept)
                out.append("\n\n")
            elif isinstance(node, Fence):
                out.append(node.opening + self.render_nodes(node.children) + node.closing)
            else:  # pragma: no cover - defensive
                raise ShellError(f"unknown node type {type(node).__name__}")
        return "".join(out)

    def render_body(self, doc: Document) -> str:
        body = "".join(
            self.render_inline_text(s.heading_raw, include_command_refs=True) + self.render_nodes(s.children)
            for s in doc.sections
        )
        if any(isinstance(n, Conditional) for n in doc.iter_nodes()):
            body = BLANK_RUN_RE.sub("\n\n", body)  # S3: markers removed ⇒ collapse blank runs
        return body

    # -- artifacts --------------------------------------------------------- #

    def render_document(self, doc: Document) -> str:
        return self.render_frontmatter(doc) + self.render_body(doc)

    def render_text(self, text: str) -> str:
        """Substitute env + ref + home slots in a plain-text artifact (sh/py/yaml/json/mjs)."""
        return self.render_inline_text(text, include_command_refs=False)

    def render_verbatim_text(self, doc: Document) -> str:
        """Render slots but keep the frontmatter exactly as authored (memory, support assets).

        Slots can appear in frontmatter values (e.g. a template's `default:` path), so the
        frontmatter is substituted in place — formatting and key order are untouched.
        """
        frontmatter = self.render_text(doc.frontmatter_raw) if doc.frontmatter_raw else ""
        return frontmatter + self.render_body(doc)

    def render_agent(self, doc: Document, overlay: Optional[dict] = None,
                     resolve: Optional[Callable[[str], str]] = None) -> str:
        """Agent artifact: canonical identity keys + adapter-owned keys from the overlay.

        (b) decision: descriptions are emitted as-is (no YAML folding at 80 columns) —
        one-time cosmetic diff vs the old build output, and no dependency on serializer width.
        """
        overlay = overlay or {}
        lines = []
        for key, value in doc.frontmatter:
            if key in self.agent_policy.drop:
                continue
            lines.append(f"{key}: {value}")
        for key, value in overlay.items():
            if resolve is not None:
                value = resolve(str(value))
            lines.append(f"{key}: {value}")
        head = ("---\n" + "\n".join(lines) + "\n---\n") if lines else ""
        return head + self.render_body(doc)

    def render_named_skill(self, doc: Document, name: str, *, agent: bool = False) -> str:
        """Project a command or agent card as a DSH-style skill bundle body.

        The skill identity is a projection value, not canonical content: a command keeps its
        file stem, a role card becomes `role-<agent>`. Canonical frontmatter contributes only
        what the adapter allows (description + transformed keys); the adapter's `add` constants
        (e.g. `user-invocable`) follow. The body renders normally, so slots and agent blocks
        still project. `agent=True` selects the adapter's `agents.frontmatter` policy, so role
        skills can be model-only while commands stay user-invocable.
        """
        policy = self.agent_frontmatter if agent and self.agent_frontmatter else self.frontmatter
        pairs = [("name", name)] + policy.apply(doc.frontmatter)
        # DSH silently skips a skill whose name or description it cannot use, so a malformed
        # projection must fail the build here instead of shipping an undiscoverable directory.
        if not SKILL_NAME_RE.match(name):
            raise ShellError(
                f"skill name {name!r} is not kebab-case — DSH would never discover it "
                f"(rename the command file, or give the adapter a kebab-case name_prefix)")
        if not str(dict(pairs).get("description") or "").strip():
            raise ShellError(
                f"skill {name!r} has no frontmatter `description` — DSH requires name + description")
        head = "---\n" + "\n".join(
            f"{key}: {self.render_inline_text(str(value), include_command_refs=True)}"
            for key, value in pairs) + "\n---\n"
        return head + self.render_body(doc)

    def render_agent_toml(self, doc: Document) -> str:
        """Codex custom agent (`agents_format: toml`): identity keys become TOML fields, the
        body becomes `developer_instructions`.

        The body goes into a multi-line *literal* string (`'''`): no escape processing, so
        markdown backslashes (regex snippets, Windows paths) stay literal. Canonical
        frontmatter beyond identity (model/tools) and the md overlay have no Codex agent equivalent today and
        are dropped — Codex inherits model/sandbox from the parent session unless a field is
        added here deliberately. `json.dumps` output is a valid TOML basic string (caveat: astral
        characters become surrogate-pair escapes, which strict TOML rejects — none exist in the
        agent identity keys).
        """
        import json

        meta = dict(doc.frontmatter)
        for key in ("name", "description"):
            if not str(meta.get(key) or "").strip():
                raise ShellError(f"codex TOML agent needs frontmatter `{key}`")
        body = self.render_body(doc).strip("\n")
        if "'''" in body:
            raise ShellError("agent body contains ''' — a TOML literal string cannot encode it; "
                             "rewrite that line in canonical/agents/")
        return (f"name = {json.dumps(meta['name'])}\n"
                f"description = {json.dumps(meta['description'])}\n\n"
                f"developer_instructions = '''\n{body}\n'''\n")

    def render_composite(self, entry: Document, modules: Sequence[Document] = ()) -> str:
        """Composite artifact: `inline` joins rendered modules; `import` emits one line each."""
        head = self.render_document(entry).rstrip("\n")
        if self.sections.kind == "inline":
            parts = [head] + [self.render_document(m).rstrip("\n") for m in modules]
            return self.sections.separator.join(parts) + "\n"
        if self.sections.kind == "import":
            names = [d.path.rsplit("/", 1)[-1].removesuffix(".md") for d in modules]
            imports = "\n".join(self.sections.template.format(name=n) for n in names)
            return f"{head}\n\n{imports}\n"
        return head + "\n"


def shell_from_adapter(agent: str, adapter: dict, sections: SectionMode = SectionMode(),
                       home: str = "", ref_map: Optional[dict] = None,
                       inline_titles: Optional[dict] = None,
                       env_map: Optional[dict] = None) -> HarnessShell:
    """Map today's adapter.yaml dialect keys onto a shell (M2). No new config syntax yet."""
    commands = adapter.get("commands") or {}
    policy_cfg = commands.get("frontmatter") or {}
    allow = frozenset(policy_cfg.get("allow") or [])
    transform = dict(policy_cfg.get("transform") or {})  # neutral -> dialect (boolean flips)
    add = tuple((str(k), str(v)) for k, v in (policy_cfg.get("add") or {}).items())
    syntactic = str(commands.get("syntax") or "/{id}")
    ref_sep = str(commands.get("ref_sep") or ":")
    ref_style = str(commands.get("ref_style") or "separator")  # separator | bare
    ref_map = ref_map or {}
    inline_titles = inline_titles or {}
    env_map = env_map or {}

    def project_env(name: str) -> str:
        if name not in env_map:
            raise ShellError(
                f"unknown environment slot {name!r} — allowed: {sorted(env_map)} "
                f"(device values are baked at build time; see {{env:...}})")
        return str(env_map[name])

    def project_home(_value: str = "") -> str:
        """This agent's own config root — the projection every `{{ref:}}` already prefixes."""
        if not home:
            raise ShellError("{{home}} needs adapter home_dir; declare it in the adapter")
        return home.rstrip("/")

    def project_ref(path: str) -> str:
        """A canonical asset reference → this agent's live form.

        Content already inlined into the composite artifact is referenced by section name
        (there is no separate file to open); everything else is a real path in the live tree.
        """
        if path in inline_titles:
            # Canonical documents are English; a section pointer must read as English too.
            return f'the "{inline_titles[path]}" section'
        if path not in ref_map:
            raise ShellError(
                f"ref {path!r} is not produced by this build — a reference target must exist. "
                f"Either the {agent} adapter does not deploy it (add it to memory / skills / "
                f"support / scripts) or the reference is stale.")
        rel = ref_map[path]
        if not home:
            raise ShellError(f"ref {path!r} needs a home_dir to project onto")
        return f"{home.rstrip('/')}/{rel}"

    return HarnessShell(
        agent=agent,
        frontmatter=FrontmatterPolicy(
            allow=allow,
            rename=transform,
            invert=frozenset(transform),  # today a transform always means "invert the boolean"
            default="drop",
            add=add,
        ),
        agent_frontmatter=_optional_policy(adapter.get("agents") or {}),
        bindings=SlotBindings(
            command_ref=lambda ref: syntactic.format(id=_command_id(str(ref), ref_style, ref_sep)),
            ref=project_ref,
            env=project_env,
            home=project_home,
        ),
        sections=sections,
    )


def _command_id(ref: str, ref_style: str, ref_sep: str) -> str:
    """Canonical `user:<id>` → the surface id.

    `bare` drops the namespace (DSH skills are one flat kebab-case name); the default
    replaces the namespace separator (Claude keeps `user:`, Codex flattens to `user-`).
    """
    if ref_style == "bare":
        return ref.split(":", 1)[-1]
    return ref.replace(":", ref_sep)


def _optional_policy(block: dict) -> Optional[FrontmatterPolicy]:
    """`agents.frontmatter` as a policy, or None when the adapter declares no agent projection."""
    spec = (block or {}).get("frontmatter") or {}
    if not spec:
        return None
    transform = dict(spec.get("transform") or {})
    return FrontmatterPolicy(
        allow=frozenset(spec.get("allow") or []),
        rename=transform,
        invert=frozenset(transform),
        default="drop",
        add=tuple((str(k), str(v)) for k, v in (spec.get("add") or {}).items()),
    )
