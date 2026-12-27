---
name: investigation-protocol
description: Investigation Protocol (Fallback) — cross-component and system-level debugging workflow. Use when symptoms span multiple services/layers, or for cross-component debugging and system-level mysteries ("investigate", "trace the problem", "it worked yesterday", "调查", "排查", "跨组件问题"). Yields to project-defined diagnostic rules when present.
---

# Investigation Protocol (Fallback)

## Yield Rule

**This skill is a fallback.** Before applying, check: does the active project define its own debugging/diagnostic workflow?

- **Yes** → Defer to the project's diagnostic rules. Do NOT apply this skill.
- **No** → Read and follow `{{ref:principles/memory/investigation-protocol.md}}` (canonical — the Four Rules: draw the data flow first, conclusions don't exceed verification scope, trace information flow before guessing root cause, forced comparison testing). Do not rely on this skill file for the actual rules.

## Always Applies (even when yielding to a project diagnostic workflow)

1. **Draw the data flow before hypothesizing** — map input → components → symptom; verify each hop's actual mechanism, don't infer from names.
2. **Conclusions don't exceed verification scope** — tested one path → conclude about that path only; negative conclusions require exhaustive, untruncated search.

Full statements: `{{ref:principles/memory/investigation-protocol.md}}`.

## Integration

- **Single-component errors** → `{{ref:principles/memory/error-handling.md}}` (the always-on floor: diagnose → verify → fix). The hypothesis table, attempt budget, and escalation format are in `{{ref:principles/memory/error-recovery.md}}`, loaded only while an error is being worked.
- **Cross-component mysteries** → this protocol locates the broken component, then `{{ref:principles/memory/error-handling.md}}` fixes it (same split: floor always-on, ceremony in `{{ref:principles/memory/error-recovery.md}}`)
