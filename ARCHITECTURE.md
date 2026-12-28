# ARCHITECTURE — the system as it is

[English](ARCHITECTURE.md) | [中文版](ARCHITECTURE.zh-CN.md)

This document describes the current system, checked against the code in `bin/harness/`. It is the
reference for *what the system is*. [DESIGN.md](DESIGN.md) is the historical design record of the
first engine: read it for *why* decisions were made. The design ideas are walked through in
[DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.md), which names the files to read for each; the
[README](README.md) is the overview and quick start.

Checked against the working tree on 2026-12-27. Counts — files, commands, tests, bytes — are
those of that day; the rules are the part that is meant to hold.

This is the deployable side of the repository. The repository's *own* harness — the
dot-prefixed directories that configure agent sessions working on this repo — is never deployed;
[AGENTS.md](AGENTS.md) describes it.

## 1. Shape of the system

```text
canonical/                 agent-agnostic content — the only place a rule is written
  principles/              entry.md + memory/ (17 modules)
  skills/ (5)  commands/user/ (14)  agents/ (4)
  templates/  scripts/
        │
        │   manifest.yaml          agent registry; always-on load order
        │   adapters/<agent>/      adapter.yaml (+ overlays, templates): what differs per agent
        │   vars.yaml              shared non-secret variables
        ▼
bin/harness/  ── build ──▶   build/<agent>/      the complete tree an agent receives
        │                                        gitignored, machine-specific, fingerprinted
        └── deploy (copy) ──▶  ~/.claude  ~/.config/opencode  ~/.codex  ~/.dsh
```

Three decisions fix the shape:

- **One relative path, two roots.** `build/<agent>/<rel>` becomes `<home_dir>/<rel>`. `deploy`
  never reads `canonical/`, and what is reviewed in `build/` is exactly what lands.
- **Rules come from data.** What differs between agents is written in `adapter.yaml`. The engine
  has no `if agent == …` branch and no table of agent names: it branches on adapter keys
  (`agents_format`, `projection`, `renderer`). Agent names appear in its comments and messages,
  not in its decisions.
- **One write path.** Only `executor.py` writes to a live directory, and only from a plan.

The engine is a Python package (3.11 or later; one third-party dependency, PyYAML):

| Layer | Module | Responsibility |
|---|---|---|
| Content (L0) | `document.py` | Parses markdown into a node model. Read-only; knows no agent |
| | `inspect_document.py` | Prints what `document.py` sees in a file: frontmatter, sections, nodes, slots, conditionals. Read-only |
| Dialect (L1) | `shell.py` | Turns a `Document` into bytes for one agent, from adapter data |
| | `lint.py` | Static checks on instruction text (§4) |
| Orchestration (L2) | `renderer.py` | `build_tree`: canonical + adapters → `build/<agent>/`. Pure; writes nothing |
| | `fingerprint.py` | Hashes the build inputs and the files it wrote; says whether a build is stale |
| | `inspector.py` | Observes the live tree. Read-only. Holds the engine's one test for a link (`is_link`) and its one walk of a tree (`walk_tree`, which `list_tree` is built on), which names a link and never walks into it; the diff, the fingerprint, the target list, the gate before a build and the build's prune read a tree through them, and the executor shares the test |
| | `planner.py` | Observed state → one action per destination. Pure |
| | `executor.py` | Applies one action. Parks, never deletes |
| | `ledger.py` | `state/deploy-manifest.json` |
| | `diff.py` | build ↔ live comparison. Read-only |
| | `doctor.py` | Pre-flight checks |
| | `device_env.py`, `areas.py` | The device-area environment step; reading the workspace registry |
| Wiring (L3) | `cli.py` | Arguments, exit codes, the order of the gates |

`docs/specs/harness-class-model.md` is the class model these layers were built against.

Of `manifest.yaml`, the engine reads `agents` and, under `content`, `principles.entry`,
`principles.memory_dir`, `principles.tier1`, `skills_dir`, `commands_dir`, `agents_dir` and
`support`. The rest is inventory for people. The agent registry has a fifth entry, `workbuddy`,
disabled and without an adapter: it keeps that deferral visible, and nothing reads it.

Of an `adapter.yaml`, the engine reads `home_dir`, `targets[].entries`, `ignore_orphans`, `entry`,
`commands`, `agents`, `agents_format`, `skills`, `support`, `scripts` and `plugins`. A `settings`
block is not read — this engine does not deploy settings — and `detect`, `install`, `verify` and
`notes` are documentation.

## 2. The pipeline and the CLI

| Command | Reads | Writes | Exit code |
|---|---|---|---|
| `build` (alias of `render`) | `canonical/`, `adapters/`, `manifest.yaml`, `vars.yaml`, device values | `build/<agent>/`, `build/.fingerprint.json` | 0; 2 when the build is refused |
| `doctor` | the sources, `build/`, the workspace registry (soft) | nothing | 0 when no check fails, else 1 |
| `deploy --agent A --dry-run` | `build/`, live, the ledger | nothing | 0; 2 when refused |
| `deploy --agent A --apply --record` | the same | a live directory, the ledger, `state/parked/`, and the user environment in the device-area step (§8) | 0 when it ran to the end; 2 when refused |
| `status [--agent A] [--json]` | `build/`, live, the ledger | nothing | 0 when every destination is `noop`, there is nothing to plan, and no link sits on a destination's path; 1 when a destination needs attention, or when such a link does — it is then named on stderr; 2 when refused: an unknown agent, an adapter without `home_dir`, or a build tree of a named agent that holds a link or cannot be read. With `--json` the output is the plan as JSON and nothing else |
| `diff [--agent A]` | `build/<agent>/`, live | nothing | 0 with findings, 1 with none, 2 when refused |

`--agent` can be repeated on every command that takes it; `doctor` takes none. `harness` below
stands for `python bin/harness/cli.py`.

**`build`**, in order:

1. Resolve the device values and print each with its source (`device: NAME=value (source)`).
2. Run the static checks once over the sources (§4). On a failure it prints `build refused: …`,
   exits with 2 and writes nothing.
3. Render each agent's complete tree: commands, agents and the entry, then memory, skills and
   support assets (§3).
4. Read the tree it is about to write into, following no link and reading all of it. A link — a
   symlink or a junction — at the tree's root, at its top level, or under an agent being built
   refuses the build: the next two steps would act through it. So does a directory that cannot be
   read — the tree's root, or one under an agent being built — since what was not seen cannot be
   vouched for. A dry run is refused as well.
5. Write only the files whose content changed, as UTF-8 with LF.
6. Remove files under `build/` that the build no longer produces — never anything in live — and
   write the fingerprint, which records the inputs and the files just written (§5). Under
   `build/<agent>/` the removal reads the tree by the walk of step 4 — a link is neither removed
   nor entered, and an agent's emptied directory keeps its own root; at the top level only
   leftover files go, behind the gate of step 4.

`--dry-run` prints the files that would change and writes nothing. `--out DIR` renders somewhere
else for inspection and leaves the repo's own `build/` alone: that tree is neither pruned nor
re-vouched for, so a fingerprint cannot be borrowed from a tree that was not built. Where `DIR`
lands is judged after resolving it, not by how it was spelled. If it is the repository itself —
by an absolute path, a relative one or a link to it — the build is an ordinary one: the tree is
pruned and the fingerprint follows it, so that a rewrite through `--out` cannot leave the old
fingerprint vouching for files built from other inputs. If it lands inside the repository's own
`build/`, the build is refused with exit 2, because nothing would ever prune or vouch for what
lands there.

Step 4 keeps the build inside its own tree. The build writes into that tree and prunes it, and
through a link a write lands wherever the link points and the prune deletes from there. On a
device that once deployed by junction, a junction left under `build/<agent>/` led to another
directory, and an ordinary build deleted the files behind it (2026-12-26). One rule runs through
the engine from there: a link is a leaf. `inspector.walk_tree` is the engine's one walk of
`build/` and of the owned entries in live, and `list_tree` is built on it: both name a link at
its own path and list nothing behind it. The target list, the fingerprint, the prune and the
orphan scan all read a tree through them. Since the target list stops at a link, `deploy` and
`status` refuse the tree of an agent whose part holds one: a plan or a report made from it would
leave the entry out without a word. A directory that cannot be read is refused on the same
grounds where a command's business goes — the tree's root, and the trees of the agents it names —
but not at the top level between them, where only the build's removal of leftover files goes.

The rule has two clauses: nothing in `build/`, or in an entry it owns in live, is listed through
a link; and nothing in `build/` is written through one. In live, a link on a destination's path is
parked first and, without `--park-links`, the deploy is refused. Where a tree itself sits is the
user's placement, and is taken as given: a build input under `canonical/` or `adapters/` that sits
behind a link is read through it, a live root that is a link is written through, and so is a
`--out` directory reached through one. One comparison is read-only on purpose: a file the build
names is compared through the links above it in live (§5).

**`deploy`** is the only command that writes to a live directory. It refuses — exit 2 — when:

1. `--dry-run` and `--apply` are given together.
2. No `--agent` is given.
3. Neither `--dry-run` nor `--apply` is given.
4. The device-area step cannot complete (§8) — unless `--no-env` is given.
5. The build is stale (§5) — unless `--force` is given. A link under the tree of a requested agent
   is refused on its own, and so is a directory there that cannot be read. `--force` does not carry
   past either: the build refuses such a tree, and a deploy that enumerated it would leave whole
   entries out of live without a word.
6. An adapter has no `home_dir`, or the agent is unknown.
7. The build produced no targets for the agent.
8. A link or a junction sits between the live root and a destination — unless `--park-links` is
   given, because copying through it would write into the link's target. A dry run is refused the
   same way: with these flags there is no plan to preview.
9. `--apply` has something to write and `--record` is missing.

Refusals 1–3 come after only the manifest and the adapters are loaded: before `build/`, live or
the ledger is read. From 5 on, an `--apply` deploy has already been through the device-area step,
which is why that step asks before it writes the user environment.

A deploy that runs to the end exits with 0 even when some destinations were skipped as `asked`;
they are listed in its summary line. With `--park-unmanaged` they are taken over instead, and a
dry run with the same flag lists each of them as `takeover`: the plan a deploy is reviewed on
is the plan of the flags that will run.

With `--park-links`, an `--apply` deploy parks each link that sits between the live root and a
destination and then builds the plan again, because the destinations behind the link are absent
once it is gone. Where links are nested, the one parked is the one nearest the live root: the
others are reached only through it, and once it is gone they are on no destination's path. A dry
run parks nothing, so it cannot show the rebuilt plan; it shows both halves instead. Each link is
listed as `park-link`, and each destination behind it as the `deploy` row the rebuilt plan will
hold, whatever that destination plans today. Without the flag a dry run is refused like an
`--apply` (refusal 8): a preview that listed nothing and exited with 0 would read as if there
were nothing to do. `status` gives the other half of that case. Where the content behind such a
link already equals the build's, its rows say `noop` and would read the same way; so it keeps the
plan as it is, names the link on stderr, and exits with 1.

## 3. The rendering model

Canonical content is written once, in the repo's own dialect. `document.py` parses a file into
frontmatter, sections, fenced code and nodes; `shell.py` turns it into bytes for one agent.

| Written in canonical | Becomes, per agent | When it cannot |
|---|---|---|
| `/user:<id>` | the agent's surface form, from `commands.syntax` and `ref_sep` | the id names no command — the build is refused (§4) |
| `{{ref:<canonical-path>}}` | the path of that asset under the agent's own home; for a Tier-1 module inlined into a flat entry, the name of its section | the agent's build does not produce the target — `ShellError` |
| `{{env:NAME}}` | the device value, baked in at build time; `WORKSPACE` and `WORK_AREA_DEFAULT` are the only names | any other name — `ShellError` |
| `{{home}}` | the adapter's `home_dir` | the adapter has none |
| `<!-- agent:NAME --> … <!-- /agent -->` | kept for `NAME`, removed for every other agent | nested, unclosed, stray or near-miss markers — `DocumentError` |

The markers must stand alone on their line; they are not recognised inside fenced code, and slots
inside fenced code are projected like any other.

A command is named by its namespace and its stem together, and both sides of that rule are
checked. A reference is judged as written: one in another namespace (`/admin:x`), or with the
namespace in another case (`/User:commit`), names no command; so does `/user:` followed by
anything that is not a clean id — an id is lowercase letters, digits and hyphens — whether it does
not start as one (`/user:.hidden`) or has an uppercase word or `_` glued to it
(`/user:checkContext`, `/user:my_cmd`), or `.` with a letter or digit (`/user:commit.md`).
Punctuation after an id is prose. The projection takes no more than a lowercase namespace and an
id: `/User:commit` and `/user:.hidden` land as written, and of `/user:my_cmd` only `/user:my` is
rewritten, so none of them is a command on any agent. A `<…>` placeholder such as `/user:<id>` is
documentation and is left alone.

A command file is judged by the same rule. One outside `canonical/commands/user/` — the directory
is compared as spelled — is still built, as `commands/<stem>.md` on Claude Code, OpenCode and
Codex CLI and as a skill on DeepSeek Harness, and `/user:<stem>` is then not its name on every
agent: the two meet on DeepSeek Harness, which drops the namespace, and nowhere else. One whose
stem is not an id would not answer to a reference on every agent; the renderer refuses it as well,
for DeepSeek Harness. A file whose extension is spelled `.MD` is a command on Windows and
invisible on a case-sensitive file system. `build` refuses all of these; `doctor` reports them
under the same check.

Each file is produced in one of two modes:

- **Rendered** — commands, agents and the entry. The shell projects frontmatter and commands.
  Frontmatter policy is `allow` (everything else is dropped), `transform` (rename a key and
  invert its boolean) and `add` (append a constant).
- **Verbatim** — memory modules, skills, support assets and scripts. The authored layout and
  frontmatter key order are kept; slots and agent blocks are still projected. Non-markdown files
  and scripts have only `{{ref:}}`, `{{env:}}` and `{{home}}` projected.

Where a difference between agents cannot be expressed as data, it is written as an
agent-conditional block, so it stays in one file next to the rule it qualifies. Two rules keep
the dialect from leaking: memory pointers are always `{{ref:…}}` slots, never a deployed path;
and skills and support assets carry no command syntax.

### One canonical dialect, four surfaces

Canonical content is written once, in the repo's own dialect. Each adapter declares how to project
it onto its agent:

| | Claude Code | OpenCode | Codex CLI | DeepSeek Harness |
|---|---|---|---|---|
| Config root | `~/.claude` | `~/.config/opencode` | `~/.codex` | `~/.dsh` |
| Always-on entry | thin `CLAUDE.md` that imports the memory modules | flat `AGENTS.md` | flat `AGENTS.md` | flat `AGENTS.md` |
| A canonical `/user:<id>` reference becomes | `/user:<id>` | `/user-<id>` | `/user-<id>` | `/<id>` |
| Commands live at | `commands/user/<id>.md` | `commands/user-<id>.md` | `commands/user-<id>.md` | `skills/<id>/SKILL.md` |
| Who can start a command | the model, unless the command is user-only | the user only: commands are TUI-only | not the model; whether the runtime loads `commands/` is unverified | the model, unless the command is user-only |
| Role agents | Markdown + overlay (`tools`, `model`) | Markdown + overlay (`mode`, `model`) | TOML | model-only skills (`role-<id>`) |

The same mechanism projects frontmatter policy and agent-conditional blocks
(`<!-- agent:NAME --> … <!-- /agent -->`). A key the agent does not understand is dropped;
`model-invocable` maps onto the agent's own switch where it has one — Claude Code and DeepSeek
Harness. OpenCode and Codex CLI have no equivalent, so the key is dropped and nothing replaces it.
`{{home}}` resolves to each agent's own config root, so a shared rule never hardcodes one.

Who can start a command is where one canonical sentence has to mean different things on different
agents. "At session start, read `SESSION-BOOTSTRAP.md`" is an instruction the model carries out the
same way everywhere, but an order to run a command is not: it can be carried out on Claude Code
and DeepSeek Harness. It cannot on OpenCode, where commands are TUI-only, nor on Codex CLI, where
whether the runtime loads `commands/` at all is unverified. Rewriting every such sentence per agent
would multiply them, so the entry states the difference once, in an agent block for each of those
two: a command the instructions order the model to run is carried out from its deployed file, and a
command they only name is left to the user, who is asked to run it. That split rests on a rule
about the instruction text rather than on a marker, because these two agents drop `model-invocable`
from the deployed files: the text may order the model to run only a command the model may run. The
static check keeps that rule where it can — it refuses the orders it recognises — and a test holds
it, for the orders either of them recognises, for the repository as it is, because a sentence that
names the user ("If the user asks, run …") is not examined. Today the always-on text orders no
command outright; the model-invocable commands it mentions (`user:check-context`, `user:consult`)
are named, not ordered.

### What a projection cannot keep

The same table read the other way. A difference that cannot be expressed as data is recorded
instead of being left for a reader to discover:

| Agent | What is dropped or changed, and why |
|---|---|
| Claude Code | Nothing is lost: canonical is written in this form. `model-invocable: false` is written as the agent's own switch, `disable-model-invocation: true`. |
| OpenCode | `allowed-tools` and `model-invocable` are dropped — the agent has no equivalent; tool limits are expressed by pinning an `agent`, and commands are invoked from the TUI only. The `user:` namespace becomes a filename prefix. A role's canonical `tools` and `model` are dropped and redeclared by the overlay (`mode`, `model`). |
| Codex CLI | `allowed-tools` and `model-invocable` are dropped and nothing replaces them, so a user-only command carries no invocability marker on this agent. A role's `model` and `tools` are dropped and inherited from the parent session. `commands/` and `skills/` are not documented at the locations this adapter uses. |
| DeepSeek Harness | Commands and role cards become skills, with the losses listed in [DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.md) §3.3. |

The source is each `adapters/<agent>/adapter.yaml`: its `notes` block and its frontmatter policy.

A build of 2026-12-27 produces 189 files: Claude Code 49, OpenCode 47, Codex CLI 47 and DeepSeek
Harness 46. DeepSeek Harness has no `commands/` or `agents/` directory: its 14 commands and 4 role
cards are both projected as skills.

## 4. Static checks on instruction text

Both checks exist for the same reason as the guardrails in `doctor`: the mistake renders
successfully, on every agent, and only misleads afterwards.

| Check | Scope | Reports |
|---|---|---|
| A `/user:<id>` reference names the command `canonical/commands/user/<id>.md`, and every command file is at that path with an id for its stem | every markdown file under `canonical/`, and every command file | `path:line: …` for a reference, with the reason it is no command; `path: …` for a command file, with the reason `/user:<stem>` is not its name on every agent |
| Model-facing text does not order a user-only command | prose in the entry, the memory modules, the role agents and the skills; fenced code is skipped | `path:line: the model cannot run the user-only /user:<id> — ask the user to run it` |

The second check is deliberately narrow, because a false positive blocks the build. It fires on
a sentence that pairs an imperative verb (run, execute, invoke, call, use, start, enter, type,
launch) with a command the model may not invoke, when the sentence names no user, ask or
suggestion and carries no negation before the verb. A negation marks a prohibition ("never run
…"); a semicolon ends its reach and a colon does not. A list item or a table row is a sentence
of its own, so one mention of the user does not exempt the orders below it, and a lead-in that
ends in a colon ("Do not:") governs the list that follows. Command bodies are out of scope: they
mix model-facing steps with text addressed to the user, where the same wording is correct.

The narrowness has a cost in the other direction: "It cannot be skipped: run …" and "Not only
run …" pass. The blind spots are listed in the docstring of `lint.py`.

Nor does it examine a sentence that names the user ("If the user asks, run …"), so by itself it
does not make every ordered command one the model may run — the property the entry's agent blocks
for OpenCode and Codex CLI lean on. A test in `tests/test_lint.py` holds it for the repository as
it is: a user-only command is ordered only as a hand-off. Both read an order in one form only —
an imperative verb of the list above aimed at the command; "commit via `/user:x`" is seen by
neither.

`build` runs both before rendering and refuses on a failure. `doctor` reports the same findings
with `file:line`. When the build cannot run — refused or crashed — its artifact-reference check
fails with a `not checked — …` detail, because there is no tree to check.

A malformed agent marker is not caught by these checks but ends the same way: the build prints
`build refused:` with the file and line, exits with 2 and writes nothing.

## 5. Deploy safety

**The fingerprint.** `build/` is generated and untracked, so git cannot say that it is stale.
`build/.fingerprint.json` therefore records both ends of a build. What it reads: the hash of
`manifest.yaml`, `canonical/`, `adapters/`, `vars.yaml`, `state/vars.local.yaml` and of the
resolved device values, and which agents were built. What it wrote: the hash of every file under
`build/<agent>/`, read back from disk. `deploy` refuses when the inputs now hash differently, when
the requested agent was not part of that build, or when the tree under a built agent is no longer
what the build wrote — a file edited, a file gone, or one that nothing produced. The last check
matters because `deploy` copies whatever sits under the adapter's entries, and equal inputs prove
only that nobody changed the sources. A link under `build/<agent>/` makes the tree stale the same
way, named at its own path: the build writes files, never links, so one that is there was put
there afterwards, and the check does not follow it to see what it leads to. `build/` itself comes
first: when it is a link, everything else would be read through it, so the tree is stale whatever
the link leads to. Such a message names a link ahead of the other changes, and its advice is to
remove the link and rebuild. A directory under a built agent's tree that cannot be read makes
the tree stale as well — whatever is under it was not seen — and so does a `build/` that cannot
be listed, so that `doctor` does not call fresh what `build`, `deploy` and `status` refuse. A
fingerprint that cannot be read is reported as unreadable, not raised. `doctor` reports the same
verdict as "build is fresh".
The device values are hashed, not their source: two shells that resolve the same values produce
the same tree, and a tree baked for another device is refused.
The fingerprint is a consistency record, not a signature — it lives in `build/` itself — and
`--force` is the explicit way past it.

**The decision.** `planner.py` is the only place that decides what to do about a destination. All
four adapters deploy copies, so the table in use is:

| State of the destination | Action |
|---|---|
| Absent | `deploy` |
| Present, with no record in the ledger | `ask` |
| A managed directory holding entries the harness did not deploy | `ask` |
| A managed copy that was replaced by a link | `park-deploy` |
| Live content differs from the build | `park-deploy` |
| The ledger's recorded hash differs from the build | `park-deploy` |
| Anything else | `noop` |

The third row is dormant while every target is a file, as it is today.

`ask` is how a file the harness did not put there is protected. It is skipped and reported; the
deploy continues with everything else. `--park-unmanaged` takes such a file over instead: the
original is parked, then the copy lands. A dry run shows that takeover only when the flag is
given.

**The write.** `executor.py` is the only module that writes to live, and keeps five rules:

- `ask`, `noop` and `commit` never touch the filesystem.
- Nothing is deleted. Whatever was at a destination is moved to
  `state/parked/<timestamp>/<path mirroring the destination>`, so two files with the same basename
  cannot overwrite each other's backup.
- A copy goes to a unique temporary file next to the destination and is moved into place
  atomically; a crash mid-write leaves the old file intact. The result is read back and compared
  by SHA-256.
- A link is parked as the link it is: what moves is the junction or the symlink, and what it points
  at is neither copied nor removed. Across volumes, where a plain move is refused, a junction is
  made again at the new place rather than copied as the directory it leads to — unless its target
  is a network path, which cannot be made again that way: the move is refused and the link stays
  where it is. A parked link still leads to its target: parking takes it off the destination's
  path, and nothing more.
- Applying an action twice converges: the second pass plans `noop`.

**The ledger.** `state/deploy-manifest.json` (device-local, gitignored) records for each
destination what was deployed and its hash. `deploy --apply` without `--record` is refused,
because an unrecorded deploy makes the next run `ask` about files it just wrote. The ledger is
saved at the end even when a later file fails. An unknown ledger schema is a hard error, never a
silent rewrite.

**Orphans.** A copy deployment never deletes, so a renamed or removed file would stay in live
forever. `diff` reports three states — `missing`, `differs` and `orphan` (live has it inside an
owned directory, build does not) — and `deploy --park-orphans` parks the orphans, except the
prefixes an adapter lists in `ignore_orphans`. A link inside an owned directory is one entry, at
its own path, and what it points at is never listed. It is an orphan when the build has nothing
below it, and parking it moves the link itself. When the build has files below it, those are
compared by reading through the link, and the link is reported as `differs` instead: it is
`--park-links`' to park, before the plan is rebuilt (§2). A link in the build tree is compared
with nothing and reported as `differs`, and what live holds below it is not judged; a directory
there that cannot be read is reported the same way. The scan used to walk into a directory
junction and list the files behind it; on a device once deployed by junction those were this
repository's own sources.

**`doctor`** runs 12 checks before a deploy: PyYAML present; manifest and adapters load; memory
pointers are repo paths; non-rendered zones carry no command syntax; no command shadows a
built-in; skill references are declared; device values use `{{env:…}}` slots; the device area is
registered; the two static checks of §4; artifact references stay inside the agent's own build;
and the build is fresh. A check that cannot run because a soft dependency is absent is neither a
pass nor a failure: without a workspace registry, `device area is registered` prints `SKIP` with
the reason, because nothing was checked, and the exit code stays 0. One that cannot run because
the build was refused is a failure (§4).

**Deploy safety in practice.** A first deploy into a fresh OpenCode config directory that contains
one file of the user's own:

```text
$ harness deploy --agent opencode --dry-run --no-env
would change: 73 | asked: 1 | total: 74

$ harness deploy --agent opencode --apply --no-env
refusing to apply 73 change(s) without --record: the ledger would desync ...

$ harness deploy --agent opencode --dry-run --park-unmanaged --no-env
would change: 74 | asked: 0 | total: 74

$ harness deploy --agent opencode --apply --park-unmanaged --record --no-env
changes: 74 | parked: 1 | asked: 0 | total: 74

$ harness status --agent opencode
summary: {'noop': 74}
```

*(output from the recorded 2026-11-30 deploy; the counts are that run's, not today's tree)*

The one `asked` destination is the file that was already there. It is left alone until the deploy
is told to take it over — the plan with that flag lists it as `takeover` — and its original
content is then kept under `state/parked/`.

## 6. Guarantees and the tests that pin them

Every guarantee above is pinned by a contract test; the suite is 19 modules and 408 tests —
407 pass on this machine and one is skipped because it needs a device-local deploy manifest.

| Guarantee | Pinned by |
|---|---|
| The document model and the marker rules | `test_document.py` |
| The agent dialect comes from adapter data | `test_shell.py` |
| Role cards: overlay injection, no re-wrapping | `test_agent_render.py` |
| The build tree is complete: one relative path, two roots | `test_build_tree.py` |
| Static checks on instruction text; that `build` refuses on them; that the always-on text orders no user-only command | `test_lint.py` |
| Deploy gates: `--record`; `--dry-run` and `--apply` exclude each other | `test_render.py` |
| Freshness fingerprint covers inputs and the files written; `--out` is judged by where it resolves | `test_fingerprint.py` |
| A link is a leaf: nothing is listed through one; `build`, `deploy` and `status` refuse a tree that holds one, and the build writes nothing | `test_inspector.py`, `test_fingerprint.py`, `test_diff.py`, `test_cli.py` |
| The decision table | `test_planner.py` |
| Observation is read-only and junction-aware | `test_inspector.py` |
| The executor is the only writer; park, never delete; a link is parked as the link; idempotent | `test_executor.py` |
| Ledger schema 2 | `test_ledger.py` |
| build ↔ live comparison, orphans included | `test_diff.py` |
| Doctor guardrails | `test_doctor.py` |
| The device-area environment step | `test_device_env.py` |
| Build → targets → deploy, end to end | `test_cli.py` |
| The deployed OpenCode always-on prompt | `test_harness_prompt.py` |
| DeepSeek Harness projections | `test_dsh_adapter.py` |

Three modules sit outside the engine and pin its content instead: `test_commit_lane.py` (the
commit review classifier), `test_deepseek_search_mcp.py` (the search MCP server, offline) and the
part of `test_harness_prompt.py` that re-derives `build/opencode/AGENTS.md` from source on every
run.

The suite needs two things that a fresh checkout does not have. A current build: tests compare
against `build/`, so run `harness build` before `pytest` whenever `canonical/` or `adapters/`
changed. And `paths.work_area_default` in `state/vars.local.yaml`: `tests/conftest.py` clears
`WORKSPACE`, `WORK_AREA_DEFAULT` and `WORK_AREA` from the environment for every test, so an
exported value never reaches a test. `.github/workflows/ci.yml` declares placeholder device values,
then runs `build`, `doctor` and the suite on Ubuntu and on Windows, with Python 3.12.

## 7. Content map

Counted on 2026-12-27 by listing every `{{ref:…}}` slot under `canonical/`: 104 slots in 29
files and 27 distinct targets, every one of which exists. The slot is the only edge the build
verifies; a file mentioned by name without a slot is not counted, and the build does not check
it.

Slots by where they are written: commands 31, Tier-2 modules 36, Tier-1 modules 18, skills 12,
templates 2, a support asset 1, the entry 4. The always-on layer — the entry and
Tier-1 — holds 22 of them, in 9 of its 12 files: `identity`, `security` and `web-search` point at
nothing and are only pointed at.

The most referenced files — change these with the range in view:

| File | Referenced by | Mainly from |
|---|---|---|
| `memory/subagents.md` | 10 files | commands, Tier-1, Tier-2, a skill, a template, the entry |
| `memory/refusal-protocol.md` | 9 files | Tier-2, commands, Tier-1, a skill, the entry |
| `memory/planning-artifacts.md` | 5 files | commands |
| `memory/identity.md` | 4 files | support assets, commands, Tier-1 |
| `memory/session-protocol.md` | 6 files | commands, Tier-2, a skill, Tier-1 |
| `memory/quality-assurance.md` | 5 files | Tier-2 |
| `memory/error-recovery.md` | 4 files | Tier-2, a skill, Tier-1 |
| `memory/review-ceremony.md` | 4 files | commands, Tier-1, Tier-2 |

No memory module is unreferenced. `memory/subagents.md` has the most slots pointing at it (17).

## 8. The workspace interface

Some commands and skills read and write a companion data repo, the *workspace*, which is not
published. The harness treats it as a soft dependency:

- The engine reads `<WORKSPACE>/areas.toml` in two places only — `doctor`, to check that the
  baked `WORK_AREA_DEFAULT` is a registered area, and the deploy step below, for the list of
  candidates. A missing registry is reported as `SKIP` — the check did not run, so it vouches for
  nothing — never as a failure.
- `soft_dependencies` in `manifest.yaml` is documentation: no engine code reads it.
- The interface itself — one script, one registry, four routing axes in a fixed order — is
  stated once, in the `/log` skill (`canonical/skills/log/SKILL.md`, "Log Location"). Other
  modules point there.

**Two names for one value.** At build time, `{{env:WORK_AREA_DEFAULT}}` also answers to the older
`WORK_AREA` in the process environment, because live Claude settings written before the rename
still export it. The alias exists for the build only: the workspace's resolver reads
`WORK_AREA_DEFAULT` and nothing else.

**The device-area step.** `{{env:WORK_AREA_DEFAULT}}` prefers the process environment, and the
workspace's resolver reads nothing else. A value that lives only in `state/vars.local.yaml`
therefore bakes into builds but never reaches the resolver. So `deploy` has one step that writes
outside the agent directories: `device_env.py` compares the area this device declares with what
the user environment holds and, with a human present, asks before writing it — `HKCU\Environment`
on Windows, an `export` line in `~/.profile` elsewhere. It invents nothing: an unknown area is an
error, and a different existing value needs an explicit choice. The change reaches new sessions
only. The step runs before the freshness gate on purpose: a fresh device may have no usable
build, and that must not block the one step that makes routing work. `--no-env` skips it.

## 9. Budgets and verified range

**Always-on size.** Claude Code loads a thin `CLAUDE.md` (5,644 bytes) that imports the 11 Tier-1
modules (24,378 bytes). The other three agents load one flat file with Tier-1 inlined: OpenCode
28,855 bytes, Codex CLI 28,493 bytes, DeepSeek Harness 28,233 bytes. The Tier-2 modules, loaded
on demand, are 34,829 bytes.

**Limits recorded for each agent:**

| Agent | Recorded limit | Source |
|---|---|---|
| DeepSeek Harness | 65,536 bytes per instruction chain; a tool result over 8,192 characters is trimmed when compaction pressure triggers | `adapters/dsh/adapter.yaml` |
| Codex CLI | Codex "stops adding files once the combined size reaches the limit defined by `project_doc_max_bytes`" — 32 KiB by default | Codex docs, `guides/agents-md`, read 2026-12-26 and recorded in `adapters/codex/adapter.yaml`; not measured live |

The page does not say whether the global file counts toward that combined size. If it does, a
flat file of about 28.2 KB leaves about 4 KB for a project's own instruction files — a trade-off
to keep in view when Tier-1 grows, not a verified failure.

**Verified range.** The tests exercise the build for all four agents. The live surface is not
verified to the same depth, and the repo records where it stops. An item missing from this table
is not thereby verified:

**What this edition records as verified on the live agent.**

| Agent | Recorded live verification |
|---|---|
| Claude Code | `/user:<id>` invocation through the `commands/user/` subdirectory (`check-context`, `consult`, `recover`; 2026-11-02) |
| OpenCode | The deployed always-on prompt, audited on 2026-11-03 (`tests/fixtures/opencode-harness-audit.md`) and re-derived from source by `tests/test_harness_prompt.py` on every run |
| DeepSeek Harness | The deployed tree and ledger at version 0.2.2-rc.5; what is still unverified — `/name` argument handling, subagents loading their role skill — is listed in `plans/dsh-adapter.md` |
| Codex CLI | No live verification is recorded. `AGENTS.md` and `agents/*.toml` sit where the docs put them; `commands/` and `skills/` are not documented at the locations this adapter uses. See the notes in `adapters/codex/adapter.yaml` |

The rest of the record is the `notes` of each `adapter.yaml` and `plans/dsh-adapter.md` for
DeepSeek Harness.

## 10. What is not implemented, and what is recorded as open

**Not implemented by this engine:**

- **The settings axis.** `bin/harness` deploys content only. The settings templates in
  `adapters/` document the intended device axis; a variant-based `settings` block is skipped
  rather than half-deployed. Codex CLI and DeepSeek Harness declare no settings.
- **Link deployment.** The planner still has the `relink` and `commit` verdicts for it, but no
  adapter uses link mode.

**Known boundaries, stated rather than hidden:**

- The fingerprint does not cover the engine's own code. After editing `bin/harness/`, run
  `harness build` yourself.
- A link is judged where the engine enumerates a tree, not everywhere (§2). A build input that
  sits behind a link is read through it, and a live root that is itself a link is written through.
- What a subagent inherits from its parent is recorded for none of the four agents. The harness
  passes context explicitly and treats fresh context as a condition to be established, not a
  property it can claim (`canonical/principles/memory/subagents.md`, "Context Passing to
  Subagents").
- Only a content failure is a refusal. Any other build error — a missing source file, malformed
  YAML — is an uncaught exception: a traceback and exit 1.
- `--json` prints JSON for `status` only; `doctor` and `diff` accept the flag and ignore it.
- `--axis all` behaves as `--axis content`.

**Recorded as open, where it was found:**

- Codex CLI: the command and skill projections point at directories the current docs do not list
  (`adapters/codex/adapter.yaml`).
- DeepSeek Harness: the `/name` argument handling and the subagent runtime are unverified;
  documentation is a separate item (`plans/dsh-adapter.md`, status line).
- The web-search rules: an open draft with unchecked next actions
  (`docs/specs/websearch-rules.md`).
- `docs/module-knowledge.md` does not exist yet (`AGENTS.md`).
- Behavioural evaluation: whether the harness changes what a model does is checked by static
  checks and by walking scenarios, not by recorded model runs. `plans/advisory-collaboration.md`
  holds eight scenarios to start from.
- `status` exits with 0 and an empty plan when an agent has no build tree, where `deploy`
  refuses the same case (§2, refusal 7).

`DESIGN.md` §7 is the phase plan of the retired engine and is not a roadmap.

## 11. Documents: current and historical

Each document says what it is in its own header: the current ones need no label, and every other
one carries a status note dated 2026-12-26.

| Status | Documents |
|---|---|
| **Current** | `ARCHITECTURE.md`, `DESIGN-PRINCIPLES.md`, `README.md`, `AGENTS.md`, `manifest.yaml`, `vars.yaml`, `adapters/*/adapter.yaml`, `docs/env-variables.md` |
| **Current — translations** | `DESIGN-PRINCIPLES.zh-CN.md`, `README.zh-CN.md`, `ARCHITECTURE.zh-CN.md` (follow the English documents; updated alongside them) |
| **Current, with a record inside** | `plans/dsh-adapter.md` (deployed; lists what is unverified), `plans/advisory-collaboration.md` (complete; the design record behind DESIGN-PRINCIPLES.md §3.2) |
| **Design companion, with a dated record** | `docs/specs/harness-class-model.md` — the model `bin/harness/` was built against, as of 2026-11-02; its second half is that day's implementation log |
| **Open draft** | `docs/specs/websearch-rules.md` |
| **Dated notes** | `docs/tips/` (device-local fixes and upstream gaps, independent of the deployment layer), `tests/fixtures/opencode-harness-audit.md` (snapshot of 2026-11-03) |
| **Historical — design (Evolution)** | `DESIGN.md` (with a then/now table at the top), `DESIGN.en.md` (its English translation; the Chinese original governs), `docs/dependency-map.md` |
| **Historical — spec and records** | `docs/specs/harness-scope-split.md` (the spec this engine grew out of), `docs/specs/skill-command-triage.md`, `docs/handoff-2026-10-27.md`, `docs/opencode-spike-2026-10-27.md` |

A historical document is kept as written. A statement in it is about the system as it was on the
date it carries; when it disagrees with this document, this document is right about the present
and the historical one is the record of why.
