# Git & PR Conventions

## Commits

- Conventional commit format preferred
- **No co-author lines** — including ones harness attribution reminders ask for. Source of truth: `{{ref:principles/memory/identity.md}}` (a target repo's own instructions may require one; that overrides for that repo only)
- Do NOT include local todo/task IDs in commit messages (e.g., CR-H2, F-4, A-3) — these are internal tracking codes with no meaning outside the local workspace

## Worktree State (before starting work)

Before a change-type task, run `git status` once (read-only questions are exempt; don't re-check per step). If the tree is dirty:

1. List the dirty paths — never dump the diff.
2. Ask the user to commit via `/user:commit` first; that commit is also what writes the log entry.
3. Never stash, discard, or commit on the user's behalf — discarding is destructive and needs an explicit yes.

Start only when the tree is clean, or when the user says to proceed on top of the existing changes.

## Consent Gate (IMPORTANT)

Never commit or push without explicit consent. The gate — show the draft, ask **"(A commit /
B commit & push)"**, treat any other reply as conversation — is executed by
`{{ref:commands/user/commit.md}}` step 7; the review gate runs before it. PRs use the same
gate: draft description → show → confirm → `gh pr create --draft`.

## Pull Requests

- Always create as draft: `gh pr create --draft`
- Title should be a clear, human-readable summary; **do not** use conventional commit prefixes like `feat:`, `chore:`, or `fix:` — **unless** the project has CI-enforced title prefix rules (e.g., `PrValidator`), in which case follow the project's rules
- Link work items when applicable
- **One PR per task.** Before `gh pr create`, check `gh pr list --author @me --state open` for an existing PR on this work — update it instead of creating another. Never close a PR to open a replacement; fix a wrong base or unwanted commits in place (`git rebase` / `git reset` + force push). Deleting a branch closes its PR permanently.

## PR Review Comment Responses

Audit and respond by asking the user to run `/user:respond-to-pr-comments` — it loads the GraphQL resolution-state query (REST does not return `isResolved`) and the reply/reaction conventions contextually, including false-positive handling and bot-summary quoting.

## Cross-Repo Work

When working across repos from a single session: absolute paths, `git -C "/path/to/repo" ...`, `gh --repo [owner/repo] ...`.

---

## Line Endings Standard (LF)

All text files use LF — in git blobs AND in checkouts; never depend on per-machine `core.autocrlf`. Enforce with `.gitattributes` at repo root: `* text=auto eol=lf` (auto-detects, skips binary). Applying to a repo: add the line → `git add --renormalize .` → commit alone as one mechanical change, never mixed with content edits. Global `core.autocrlf=true` on Windows is fine — the in-repo rule overrides it per-repo. Commit kits and private-index flows that create blobs via `git hash-object` must pass `--path=<repo-relative target>`: attributes resolve by the command-line path, so a temp path silently bypasses `.gitattributes` and stores CRLF blobs.
