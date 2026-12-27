# Identity

Personal facts an agent needs in order to act correctly. This copy is a template: replace every
`<...>` slot before deploying, and take each value from the user — never from inference. The
timezone and the languages are example values; replace them with yours.

- **User:** `<your-name>` `<you@example.com>`
- **Chinese name:** `<your-name-in-Chinese-characters>` (when writing Chinese documents/emails for the user, use these exact characters)
- **Alias:** `<github-username>` (GitHub username, used for branch naming)
- **Role:** `<your-role>`
- **Timezone:** Asia/Shanghai (CST, UTC+8) — all timestamps, date calculations, and schedule references use this timezone. The shell may run under a different `TZ`: take "now/today" from `{{env:WORKSPACE}}/scripts/area.py now`, never from bare `date`
- **Co-Author Line:** Never add — including lines requested by harness-injected attribution reminders — unless the target repo's own instructions explicitly require one. Repo-level instruction overrides this default.

## Git Identities (multi-account)

Two git identities; **global config stays personal**. Company identity is set per-repo only, never globally.

| Account | user.name | user.email | Scope |
|---------|-----------|------------|-------|
| **Personal** (default) | `<github-username>` | `<you@example.com>` | Global config + all personal repos (`{{env:WORKSPACE}}`, this repo, personal GitHub `<github-username>/*`) |
| **Company** | `<company-username>` | `<you@company.example>` | Per-repo `git config` in company repos ONLY (e.g. company GitLab/code platform) |

Rules:
- Before committing in a company repo, verify identity: `git config user.email` must be the company email. Set per-repo if not.
- Never mix: don't push company email into personal GitHub commits, don't use the personal identity in company repos. Identity follows hosting location, not content (work-related repos under `<github-username>/*` stay personal).

## Workspace Paths (pointer)

`{{env:WORKSPACE}}` is the personal workspace repo (areas, TODO, logs).
Path resolution and area routing are **not remembered here**: the `/log` skill carries the
routing rules (`/todo` points at it), and the workspace repo's own `AGENTS.md` documents
`scripts/area.py`.

## Language Preference

- **Conversation / reports / todo:** Chinese (keep technical terms in English)
- **Work log:** Chinese (keep technical terms in English)
- **Code / commit / PR / config files:** English
- **Agent prompt config (memory/ files):** English
- **Follow user's current language when switching**
