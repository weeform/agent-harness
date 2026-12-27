---
description: Invoke a specific subagent for outside perspective ("consult", "咨询", "second opinion", "外部视角"). Model-invocable where the agent allows it.
allowed-tools: Agent, Bash, Read
---

Consult a specialist subagent for their perspective. Usage: /user:consult [persona]

Valid personas: engineer, pm, researcher, architect

## Process

1. **Pick the persona**
   Extract persona from $ARGUMENTS. If not provided or invalid, list options and ask.

2. **Gather Context**
   Carry what every spawn must carry, per `{{ref:principles/memory/subagents.md}}` "Context Passing to Subagents":
   - **Original objective** — copied verbatim from the user's request or the governing spec: not a summary of it, not a pointer to it
   - **Spec** — the path of the governing spec (`specs/<name>.md`), when one exists
   - The situation and the question: what was tried, decided and ruled out, and what the subagent's perspective is needed on

3. **Invoke Subagent**
   Spawn the appropriate agent — by the invocation method recorded for this agent in
   `{{ref:principles/memory/subagents.md}}` "Invocation Methods" — with:
   - Model: do not pin — agent frontmatter / backend model mapping decides (see the same file, "Model Selection")
<!-- agent:claude -->
   - `subagent_type`: matching the requested persona
<!-- /agent -->
<!-- agent:opencode -->
   - The `subagent` tool, with `agent: <persona>` — OpenCode names the role with `agent`, not
     `subagent_type`
<!-- /agent -->
<!-- agent:codex -->
   - No `subagent_type`: the role is the custom agent `<persona>`, a TOML file under
     `~/.codex/agents/`. Codex runs a subagent only on an explicit request from the user, and
     a `/user:consult` the user started is one: run that agent with the prompt below and wait
     for its result before presenting. If you reached these steps by reading this file on your
     own initiative, ask the user first and wait. If no agent ran, say so and stop here: the
     presentation step has nothing to show, and a consultation that did not happen is never
     reported.
<!-- /agent -->
<!-- agent:dsh -->
   - Call the `subagent` tool with `description`, `prompt` (open it with
     `Call skill({ name: 'role-<persona>' }) and follow it.`) and optional `name`. DSH has no
     `subagent_type`; the role comes from the loaded role skill.
<!-- /agent -->
   - **Original objective** — verbatim (step 2), with the path of the governing spec when there is one
   - Current situation summary
   - The specific question or area to evaluate
   - A request for actionable feedback

4. **Present the perspective**
   Relay what the subagent returned — findings, recommendations, concerns — with its evidence
   paths, marking what is verified versus inferred. The persona's own Deliverable section
   defines the shape; do not pad it.

5. **Hand the decision back**
   Whether to act on any of it stays with the user. Ask whether to apply it; the consultation
   itself is not authorization.
