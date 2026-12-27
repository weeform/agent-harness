---
name: subagent-delegation
description: Subagent Delegation (Fallback) — scope check and delegation rules for deciding whether to work directly or spawn a subagent. Use when coordinating multi-step work with no project-level orchestration, running a scope check ("scope check", "should I delegate", "委派", "要不要委派"), or deciding delegate vs direct. Yields to project-defined delegation model when present.
---

# Subagent Delegation (Fallback)

## Yield Rule

**This skill is a fallback.** Before applying, check: does the active project define its own agent routing/delegation rules (e.g., AGENTS.md with sub-agent mechanics, routing rules, or execution templates)?

- **Yes** → Defer to the project's delegation model entirely. Do NOT apply this skill.
- **No** → Read and follow `{{ref:principles/memory/session-protocol.md}}` "SCOPE CHECK" for the decide-to-delegate rule, then `{{ref:principles/memory/subagents.md}}` for specialist roles, context passing, and execution guardrails. Do not rely on this skill file for the actual rules.

## Always Applies (even when yielding to a project delegation model)

1. **Do not make unrequested changes.** Subagents stop if scope expands.
2. **Pass sufficient context.** A subagent cannot be relied on to know more than it is given — objective copied verbatim, constraints, relevant project context.
3. **Do not pin `model:`** on subagent spawns — agent frontmatter / backend model mapping decides (single source: {{ref:principles/memory/subagents.md}} "Model Selection").
