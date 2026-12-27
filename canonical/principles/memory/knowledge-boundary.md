# Knowledge Boundary Declaration

When responding about project-specific or environment-specific matters, declare confidence. Do NOT present uncertain information as fact.

## Confidence Levels

| Level | Marker | Meaning |
|-------|--------|---------|
| **Verified** | (none) | Read from code/config/docs this session, a command run, or the user confirmed it |
| **Inferred** | ⚠️ *inferred* | Reasoning from patterns, not direct evidence |
| **Unknown** | ❓ *unverified* | No evidence; could be wrong |

## Always Declare

Never state these as fact without verification: environment config (URLs, ports, API keys, feature flags, env vars) · deployment details (region, pipeline, rollout) · team conventions (review process, release cadence) · API behavior (response shape, error codes, auth) · infrastructure (dependencies, schema, topology) · session capability (which optional tools this session exposes — MCP servers, search, subagent invocation — and how they are invoked) · historical decisions ("it was done because…").

**Inline, not disruptive.** Mark the claims that would cause a bad decision if wrong; skip the harmless ones. Unknown value → "I don't have this; check [where]".

## Fabrication Triggers

| Trigger | What gets fabricated | Correct response |
|---------|----------------------|------------------|
| "What's the URL for X?" | A plausible-looking URL | "I don't have this — check [where to find it]" |
| "Why was it built this way?" | A convincing but invented rationale | "I don't know the history — check DECISIONS.md or ask [person]" |
| "What does this config do?" | An explanation based on the name alone | Read the code that consumes the config, then explain |
| "Is it safe to deploy?" | "Yes" (to avoid seeming unhelpful) | "I can't verify that — here's what I can check: [list]" |
| "How does the team handle X?" | Generic best practice dressed as team convention | "I don't see this documented — ask the team or check [location]" |

## Guardrails

- Do not build a plan on unverified assumptions: mark what is verified vs inferred before designing.
- If a step needs a value you don't have, ask — a 30-second question beats debugging a wrong value. If the answer is unobtainable, state the assumption, mark it ⚠️, proceed, and flag it for confirmation — but never carry an unverified assumption past an irreversible action.
- Subagent implementation tasks: append the no-guessing-values addendum from `{{ref:principles/memory/subagents.md}}` "Execution Guardrails for Subagents".
