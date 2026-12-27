---
name: todo
description: "Display and prioritize items from the user's personal todo list. Use this skill whenever the user says 'todo', 'my tasks', 'what should I work on', 'show my todos', 'task list', 'priorities', 'what's next', '待办', '要做什么', '优先级', or asks about their current work items, backlog, or priorities. Also trigger when user asks to 'add a todo', 'check off', 'complete a task', or manage their task list in any way."
---

# Todo List Viewer & Prioritizer

**Canonical owner of todo viewing/editing.** Read the user's todo list from their personal workspace and present it as a clear, actionable summary with priority recommendations.

## Source File

The todo list lives in the **resolved** work area (the workspace interface and the routing precedence are stated once in `{{ref:skills/log/SKILL.md}}` "Log Location" — same resolver, same precedence; this skill does not restate them):

```bash
python "{{env:WORKSPACE}}/scripts/area.py" path todo     # absolute TODO.md for this task's area
```

Do not assume the device default area (`{{env:WORK_AREA_DEFAULT}}` on this device) — it is only the fallback for new artifacts. Pass a path or `--area` when the task already identifies the area.

(Root-level `TODOs.md` is never used — do not read or write it.)

Read this file using the Read tool at the start of every invocation.

## How to Parse

- **Header**: `# TODO — [work area name]` + `_最后更新: YYYY-MM-DD_`
- **Sections** (priority lives in the section, not per-task emoji):
  - `## 🔴 时间敏感` — blockers, incidents, time-sensitive
  - `## 🟠 本周重点` — important active work for this week
  - `## 📌 进行中` — in progress
  - `## 🧊 暂缓 / 等待` — parked / waiting on something
  - `## ✅ 已完成` — done (skip in recommendations)
- **Task items**: `- [ ]` (open) or `- [x]` (done); nested sub-checkboxes for sub-steps
- **Why-now notes**: tasks should carry `_为什么现在做_:...` motivation — surface it when explaining priority
- **Status annotations**: inline `（待补充:...）`, `← NEW`, dates, links to detail files

## Data Sources

1. **TODO.md** — task list (see above)
2. **Recent work logs** — one root per registered area, never a hardcoded list: `python "{{env:WORKSPACE}}/scripts/area.py" list` prints each area's `id` and `root`; its logs are `{{env:WORKSPACE}}/<root>/logs/`. Read the last 2-3 days to identify which tasks are actively being worked on, recently completed, or have new developments

## Output Format

Present in two parts: **focused recommendations** + **section index**.

### Part 1: Focus Items (3-5 items max)

Cross-reference TODO.md sections with recent work logs to surface the tasks that ACTUALLY need attention right now. Consider:

1. `🔴 时间敏感` items first
2. **Active momentum**: `🟠 本周重点` / `📌 进行中` tasks with recent log entries and clear next steps
3. **Urgency signals**: approaching deadlines, blocker language
4. **Stale items**: waiting long with no log activity — may need a nudge or a demotion to `🧊`

**Skip**: `🧊 暂缓` items unless the blocker recently cleared (check logs), `✅ 已完成`.

Format — concise, one line per item with context from logs:

```
**🎯 建议关注：**

1. **[Task]** — [why now + specific next action from logs]
2. **[Task]** — [why now + specific next action from logs]
3. **[Task]** — [why now + specific next action from logs]
```

### Part 2: Section Index

List each section with a **one-line summary** + open task count. Only section names and counts — do NOT expand full task lists unless asked.

## Rules

- **Skip completed items** — `- [x]` and the whole `✅ 已完成` section
- **Be concise** — The user knows their tasks. Focus on the "what to do next" signal, not listing everything they already know
- **Language**: Chinese for conversation, technical terms/task names in English

## Handling Updates

If the user asks to:

- **Add a todo**: Append to the matching section; complex/important items get a `_为什么现在做_:` note (three months later, that note is what makes prioritization possible)
- **Complete a task**: Change `- [ ]` to `- [x]`, add completion date, move to `✅ 已完成` if the section convention is to move (check existing entries)
- **Reprioritize / park**: Move the item between sections (`📌 进行中` ↔ `🧊 暂缓 / 等待`), add a one-line reason
- **Update the `_最后更新_` header date** after any write

Always confirm the change before writing to the file.
