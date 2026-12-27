---
name: workflow-discipline
description: Workflow Discipline (Fallback) — task classification (Level 1/2/3) and execution ceremony rules. Use when executing multi-step changes with no project-level workflow defined, when classifying a task ("classify this task", "what level is this", "任务分级", "工作流纪律"), or when ceremony guidance is needed. Yields to project-defined workflow when present.
---

# Workflow Discipline (Fallback)

## Yield Rule

**This skill is a fallback.** Before applying, check: does the active project define its own execution workflow (e.g., AGENTS.md with Phases/Workflow sections, or CLAUDE.local.md with execution rules)?

- **Yes** → Follow the project's phases and ceremony. The Level 1/2/3 **labels** still apply wherever an on-demand rule keys off them (e.g. the `error-recovery` fix-attempt budget); if the project defines its own levels, use the project's.
- **No** → Read and follow `{{ref:principles/memory/workflow-discipline.md}}` (canonical — task classification Level 1/2/3, Change Brief, Rollback). Do not rely on this skill file for the actual rules.

## Always Applies (even when yielding to a project workflow)

1. **Do not auto-commit.** Explicit user confirmation before `git commit` or `gh pr create`.
2. **Understand before acting.** Resolve uncertainty that could change the goal, scope, main path, cost, or risk before dependent work. Use available facts first; apply the collaboration contract in `{{ref:principles/memory/refusal-protocol.md}}`. Clear, authorized work needs no repeated confirmation.
