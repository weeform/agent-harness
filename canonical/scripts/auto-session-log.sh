#!/usr/bin/env bash
# auto-session-log.sh — SessionEnd hook script
# Appends session metadata to $WORKSPACE/logs/sessions/YYYY-MM-DD.json (JSON Lines)
#
# Hook input (stdin): JSON with session_id, transcript_path, cwd, reason, hook_event_name
# Output: none (appends to file)

set -euo pipefail

# WORKSPACE is baked at build time ({{env:WORKSPACE}}) — live scripts need no environment.
# An explicit env var still wins, so a one-off override stays possible.
WORKSPACE="${WORKSPACE:-{{env:WORKSPACE}}}"
if [ ! -d "$WORKSPACE" ]; then
  echo "auto-session-log: WORKSPACE=$WORKSPACE is not a directory — session metadata not written" >&2
  exit 0
fi

SESSIONS_DIR="$WORKSPACE/logs/sessions"

# Beijing time from the workspace time source: agent shells run TZ=UTC, so bare `date`
# would file the session under the wrong day (and stamp it 8h off). If the helper is
# unavailable (workspace not pulled / no python), skip writing rather than record a UTC
# date — exit 0 so the hook never errors.
PY="$(command -v python || command -v python3 || true)"
AREA_NOW=""
if [ -n "$PY" ]; then
  AREA_NOW="$("$PY" "$WORKSPACE/scripts/area.py" now 2>/dev/null)" || AREA_NOW=""
fi
if [ -z "$AREA_NOW" ]; then
  echo "auto-session-log: workspace time source unavailable — session metadata not written" >&2
  exit 0
fi
TODAY="${AREA_NOW% *}"
TIMESTAMP="${AREA_NOW/ /T}+08:00"
OUTPUT_FILE="$SESSIONS_DIR/$TODAY.json"

# Ensure directory exists
mkdir -p "$SESSIONS_DIR"

# Read hook input from stdin
input=$(cat)

# Extract fields (graceful fallback if jq unavailable)
if command -v jq &>/dev/null; then
  session_id=$(echo "$input" | jq -r '.session_id // "unknown"')
  transcript_path=$(echo "$input" | jq -r '.transcript_path // "unknown"')
  cwd=$(echo "$input" | jq -r '.cwd // "unknown"')
  # why the session ended: clear | resume | logout | prompt_input_exit | other.
  # Recorded so "does /clear actually fire this?" is answerable from the log.
  reason=$(echo "$input" | jq -r '.reason // "unknown"')

  # Write JSON line
  jq -n -c \
    --arg ts "$TIMESTAMP" \
    --arg sid "$session_id" \
    --arg tp "$transcript_path" \
    --arg wd "$cwd" \
    --arg rs "$reason" \
    '{timestamp: $ts, session_id: $sid, cwd: $wd, transcript_path: $tp, reason: $rs}' \
    >> "$OUTPUT_FILE"
else
  # Fallback: write raw metadata without jq (escape and truncate safely)
  raw_escaped=$(echo "$input" | head -c 500 | sed 's/\\/\\\\/g; s/"/\\"/g' | tr -d '\n\r')
  echo "{\"timestamp\":\"$TIMESTAMP\",\"session_id\":\"unknown\",\"cwd\":\"unknown\",\"transcript_path\":\"unknown\",\"reason\":\"unknown\",\"raw_input\":\"$raw_escaped\"}" \
    >> "$OUTPUT_FILE"
fi

exit 0
