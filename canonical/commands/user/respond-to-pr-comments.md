---
model-invocable: false
description: Respond to PR review comments with proper reactions and replies
allowed-tools: Bash, Read, Write, Edit, Grep, AskUserQuestion
---

Interactive workflow to address PR review comments per git conventions.

Usage: /user:respond-to-pr-comments [pr-number]

## Process

1. **Identify PR**
   - Use $ARGUMENTS or detect: `gh pr view --json number --jq .number`

2. **Fetch Comments (GraphQL — REST does not return isResolved)**

   ```bash
   gh api graphql -f query='{ repository(owner:"OWNER", name:"REPO") { pullRequest(number:N) {
     reviewThreads(first:50) { nodes { id isResolved isOutdated path line
       comments(first:1) { nodes { databaseId author { login } body } } } } } } }'
   ```

   Filter to threads with `isResolved: false`, from reviewers (not PR author). Report each as RESOLVED / OPEN / OPEN OUTDATED.

3. **Assess each open thread into a pending list.** For every unresolved thread, gather:
   reviewer, file:line, the comment body, the surrounding code, and your assessment —
   valid finding, false positive (with the evidence that shows it), or stale. Propose one
   action per thread: fix the code (what the change is), reply (draft text), or react.

4. **Confirm before acting.** Show the pending list as a table — thread, assessment, action,
   draft reply — and let the user confirm or edit item by item. Nothing is sent and no code is
   changed before this.

5. **Execute the confirmed items.**
   - Reaction: `gh api .../comments/{id}/reactions -X POST -f content='+1'`
   - Reply: post the confirmed draft as written
   - Code fix: make the change and stage it — `git add [file]`

6. **Close out.**
   - Summary: what was done per action type, and any thread left untouched
   - Commit fixes via the commit workflow — confirm with **(A commit / B commit & push)**

## Response Conventions (canonical here; git-conventions points to this command)

- **+1 reaction:** Trivial/mechanical fix, followed instructions exactly
- **Text reply:** Architectural decisions, different approach taken, or non-obvious fix
- **-1 + reply:** False positive with explanation (e.g., "False positive: [reason]")

  Common false-positive types: misunderstood execution flow, incorrect API assumptions, over-cautious warnings, stylistic preferences

- **Bot summaries:** Quote issue title and location: `**Issue: "Title" (lines X-Y):** Response` — never bare "#1" references (they break when the summary updates)
