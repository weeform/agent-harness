---
model-invocable: false
description: Set project-level company git identity for current repo (company git / 切换公司账号).
---

# Company Git Setup (/user:company-git)

Configure current repo to commit with the company identity, project level only.

## Identity

| Key | Value |
|-----|-------|
| user.name | `<company-username>` |
| user.email | `<you@company.example>` |

Source of truth: `{{ref:principles/memory/identity.md}}` (Git Identities section). If that file disagrees with table above, memory file wins — verify before applying.

## Steps

1. Verify we are in a git repo (`.git/` exists, or `git rev-parse --show-toplevel` succeeds). If not, stop.
2. Show current project-level identity:

   ```bash
   git config --local --get user.name
   git config --local --get user.email
   ```

3. If already configured to target values, report idempotent success and stop.
4. Apply (project level only, never `--global`), with both values read from the Git Identities table:

   ```bash
   git config --local user.name "<company-username>"
   git config --local user.email "<you@company.example>"
   ```

5. Verify:

   ```bash
   git config --local --list | grep ^user\.
   ```

6. Report succinctly in user language:

   Done. Project-level git identity set:
   user.name = <company-username>
   user.email = <you@company.example>

## Guardrails

- Never touch global config.
- Only write `user.name` and `user.email`.
- If local identity is different non-company identity, show it and ask before overwrite.
