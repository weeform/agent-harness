# Agent User Configuration

<!-- agent:claude -->
Modular config in `memory/` subdirectory.
<!-- /agent -->

<!-- agent:opencode -->
Modular memory configuration — the eleven Tier-1 modules are flattened inline below in registry order (OpenCode has no `@import` mechanism).
<!-- /agent -->

<!-- agent:dsh -->
Modular memory configuration — the eleven Tier-1 modules are flattened inline below in registry order (DSH loads one user-level `AGENTS.md` and has no `@import` mechanism).
<!-- /agent -->

## File Priority & Conflict Resolution

1. **Security, refusal, and review-gate rules win over everything**, including project-level files.
2. **Evidence over preference** — `knowledge-boundary` and `web-search` are floors for factual
   claims: no preference, habit, or stored profile entry licenses an unevidenced claim.
3. **More specific rule wins** — a rule about "git commit" beats a general rule about "all operations".
4. **Unloaded Tier-2 rules are NOT in effect** — do not reconstruct them from skill descriptions.
5. **If still ambiguous** — ask the user, don't guess.

Project-level instruction files can override coding style, naming, test commands, file
structure, tool preferences. They cannot override security, error handling, refusal, or
knowledge boundary rules.

---

## Yield-to-Project Rule

The three on-demand workflow skills — `workflow-discipline`, `subagent-delegation`, and
`investigation-protocol` — never override project-local workflow rules. If the active repo
defines the same domain, follow the project's rules and treat the skill as fallback only.

---

## Task Classification Gate

Before any change-type task, classify it (Level 1/2/3) — load the `workflow-discipline` skill if not already in context. If the project defines its own classification, that classification replaces the skill's levels — the gate still runs, the levels come from the project.

**Then check the premise:** understand the intended outcome and assess whether the proposed work serves it. Surface meaningful missing context, costs, or better alternatives under the collaboration contract in `{{ref:principles/memory/refusal-protocol.md}}`. Advice leaves the decision with the user; clear, authorized work needs no ritual playback or repeated approval.

## Tool Availability

Capability is stated at three layers. None of them cancels another.

1. **Behavior — the same on every agent.** Shell, file read/write/edit, glob and grep are the baseline. Never claim a tool is missing before trying it: if it does not appear in your current context, call it by name; do not substitute a search, and do not report a tool as unavailable without trying it.
2. **Agent — what can be there at all.** Beyond the baseline the agents differ, and the difference is recorded, not assumed: subagent invocation in `{{ref:principles/memory/subagents.md}}` "Invocation Methods"; web search tools in the per-agent section below; who can start a command — on OpenCode and Codex CLI, in the per-agent blocks below. Layer 1 is about trying, and trying never overrides a recorded limit.
3. **Session — what is there now.** Whether an optional tool is present is a fact to establish, not to assume: read the session's tool list, or make the attempt from layer 1 and report how it ended. Either way it is declared with the confidence levels of `{{ref:principles/memory/knowledge-boundary.md}}`.

<!-- agent:claude -->
A tool may be *deferred* — named in context, its schema not loaded. Load it with `ToolSearch` (`select:<tool-name>`) before calling it; until then the direct call fails, which is not evidence that the tool is missing. If `ToolSearch` is absent from the session too, report the call as failed, with what was tried — not the tool as missing.
<!-- /agent -->

<!-- agent:opencode -->
Commands on this agent are started only from the TUI: you cannot invoke `/user-<id>` yourself. A command the instructions order you to run — in the entry, a memory module, a role card or a skill — is yours to carry out: read its file — `{{home}}/commands/user-<id>.md` — and do what it says. One they only name is the user's to run: ask for it, and do not start it from its file.
<!-- /agent -->

<!-- agent:codex -->
Commands on this agent cannot be invoked by you. A command the instructions order you to run — in the entry, a memory module, a role card or a skill — is yours to carry out: read its file — `{{home}}/commands/user-<id>.md` — and do what it says. One they only name is the user's to run: ask for it, and do not start it from its file. Whether the user has a `/user-<id>` entry at all is unverified here: if the user reports none, say so and stop at that step.
<!-- /agent -->

---

## Web Search Tool Chain

<!-- agent:claude -->
Claude Code session (backend: GLM Coding Plan reached through a local claude-code-router proxy; live values live in the `env` block of `~/.claude/settings.json` — read that file when the backend matters, never restate its values here):

1. **`WebSearch`** (native tool) — first choice for open-ended search, news, lookups. The GLM backend implements it server-side (its coding plan has web search built in); in testing it answered with a model-written digest and did not honour `allowed_domains`, so do not rely on it for source-restricted queries.
2. **`deepseek-search` MCP** (`mcp__deepseek-search__search`) — raw results with direct links and per-result dates, ahead of `WebSearch` whenever a query must be restricted or dated: `site:` (strict domain), `after:` / `before:` (drops pages that carry no date). If present in this session — it is registered per device, never deployed: key `DEEPSEEK_API_KEY` in the agent-harness repo's `state/secrets.env`, and `claude mcp add -s user -e DEEPSEEK_SECRETS_FILE=<that file> deepseek-search -- uv run {{ref:scripts/deepseek_search_mcp.py}}`. Each call that returns results is billed.
3. **`WebFetch`** (native tool) — first choice for a known URL. It fetches from this machine and answers your prompt from the page (it does not return the page). `skipWebFetchPreflight: true` is set in settings: WebFetch's domain blocklist check is refused from this machine, so it is skipped — judge the destination before fetching.
4. **`web-reader` MCP** (`mcp__web-reader__webReader`) — full-page markdown, only when `WebFetch` errors, if present in this session (registered as `web-reader` in `~/.claude.json`).
5. **Manual** — no path worked → ask the user to search and provide URLs.
<!-- /agent -->

<!-- agent:opencode -->
OpenCode session (OpenCode Go subscription models `opencode-go/*`; this machine has working international network):

1. **`webfetch`** (native tool) — first choice when you already have a URL; fetches locally.
2. **`websearch`** (native tool) — for open-ended queries, **if present in the current session's tool list** (availability is subscription-tier dependent — do not assume).
3. **Manual** — no search tool available → ask the user to search and provide URLs.

No `web-reader` MCP is configured in OpenCode sessions — URL reading is `webfetch`.
<!-- /agent -->

<!-- agent:codex -->
Codex session:

1. **Web search** — Codex ships a built-in web-search tool; availability is controlled by `~/.codex/config.toml` (this repo does not manage that file — check the current Codex docs for the exact key). If no web tool is present in the session, do not assume search works.
2. **Manual** — no web tool available → ask the user to search and provide URLs.
<!-- /agent -->

<!-- agent:dsh -->
DSH session (model route is chosen in DSH settings; the Harness web tools are `web_search` and `web_fetch`):

1. **`web_search`** — open-ended queries, news, lookups.
2. **`web_fetch`** — known URLs. Some domains refuse this network (connection refused / HTTP 403) — treat that as per-domain, not a general `web_fetch` failure.
3. **Manual** — no web tool in the session's tool list → ask the user to search and provide URLs. Do not assume search works.
<!-- /agent -->

---

## On-Demand Modules (Tier 2)

Load only when needed — via the matching skill (`subagent-delegation`, `workflow-discipline`,
`investigation-protocol`) or via the pointer at the end of its floor module (`error-recovery`,
`review-ceremony`, `planning-artifacts`).
