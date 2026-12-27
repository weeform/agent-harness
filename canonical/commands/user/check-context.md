---
description: Check current context window usage ("check context", "查看context", "上下文用量"). Model-invocable where the agent allows it.
allowed-tools: Bash
---

Check the current context window usage.

## Instructions

1. Measure current context usage (built-in slash commands are not model-invocable — use this agent's path):
<!-- agent:claude -->
   Read this session's transcript and take the newest main-thread (non-sidechain) assistant
   `usage` entry — its `input_tokens + cache_read_input_tokens + cache_creation_input_tokens`
   approximates what the next request will carry (the newest message's own `output_tokens` and
   pending tool results are excluded):

   ```bash
   F=""
   for BASE in "$(pwd -W 2>/dev/null)" "$(pwd)"; do
     SLUG=$(echo "$BASE" | sed 's/[^A-Za-z0-9]/-/g')
     F=$(ls -t {{home}}/projects/"$SLUG"/*.jsonl 2>/dev/null | head -1)
     [ -n "$F" ] && break
   done
   [ -n "$F" ] || { echo "no transcript found for this directory"; false; }
   LIMIT=${CLAUDE_CODE_MAX_CONTEXT_TOKENS:-200000}
   python - "$F" "$LIMIT" <<'PY'
   import json, sys
   last = None
   for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
       try:
           d = json.loads(line)
       except ValueError:
           continue
       m = d.get("message") or {}
       if d.get("type") == "assistant" and m.get("usage") and not d.get("isSidechain"):
           last = m["usage"]
   if not last:
       sys.exit("no usage entry found in transcript")
   used = sum(last.get(k, 0) for k in
              ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
   limit = int(sys.argv[2])
   print(f"used={used} limit={limit} pct={round(100 * used / limit, 1)}")
   PY
   ```

   Slug rule: cwd with every non-alphanumeric character replaced by `-` (`pwd -W` first for the
   Windows form, plain `pwd` as fallback). `{{home}}` stays unquoted on purpose — a quoted tilde
   does not expand. The limit falls back to 200000 when `CLAUDE_CODE_MAX_CONTEXT_TOKENS` is unset;
   on a wider window that fallback overstates the percentage (biased toward the alert thresholds).
   The newest `.jsonl` is normally this session; with a second active session in the same directory
   the numbers may be its instead — say so if the file's recent activity looks foreign. Dedent the
   fence before running it — the listing sits indented under step 1, but a heredoc terminator must
   start at column 0 and the Python inside is indentation-sensitive.
<!-- /agent -->
<!-- agent:opencode -->
   - Run: `python "{{ref:scripts/context-usage.py}}"`
   - It reads the local API (active session → per-message tokens → model `limit.context`) and prints this exact report. Relay its numbers; do not re-derive them.
<!-- /agent -->
<!-- agent:codex -->
   No local measurement path is deployed for Codex — report qualitatively (conversation length,
   tool-output volume) and say so explicitly; the Codex UI shows thread context if the user
   wants numbers.
<!-- /agent -->
<!-- agent:dsh -->
   No local measurement path is deployed for DSH — report qualitatively (conversation length,
   tool-output volume) and say so explicitly; the DSH client shows per-turn token usage if the
   user wants numbers.
<!-- /agent -->
2. Report the numbers with their alert level and the matching recommendation:

   | Level | Usage | What to tell the user |
   |---|---|---|
   | NORMAL | < 80% | working headroom, nothing to do |
   | CAUTION | 80–90% | start moving toward a checkpoint — handoff or commit |
   | WARNING | 90–95% | checkpoint now; name what must survive the session |
   | CRITICAL | > 95% | stop and checkpoint immediately |

3. If the measurement path is unavailable or errors, say so explicitly and give only
   qualitative advice — never invent token counts.

## Example

The claude path prints `used=45120 limit=1048576 pct=4.3` — reported as: "4.3% of a 1,048,576
window — plenty of headroom, continue as planned." A CAUTION reading would instead name the
checkpoint to move toward and what must survive it.
