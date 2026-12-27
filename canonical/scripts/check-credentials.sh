#!/bin/bash
# Credential gate for config write-back (shared by deploy-config Phase 7.0
# and sync-config). Mechanism-level enforcement: grep checks, not prose.
#
# Usage: check-credentials.sh <repo-root> [file...]
#   repo-root  - the claude-config repo working copy
#   file...    - optional: restrict scanning to these paths; default = whole repo
# Exit codes: 0 = clean | 1 = violations found (printed to stderr)

set -u
REPO="${1:?usage: check-credentials.sh <repo-root> [file...]}"
shift || true

if [ $# -gt 0 ]; then
  TARGETS=("$@")
else
  TARGETS=("$REPO")
fi

violations=0
report() { echo "CREDENTIAL VIOLATION: $1" >&2; violations=$((violations+1)); }

# 1. Live token patterns (API keys etc.) - anywhere in target set
while IFS= read -r hit; do
  report "live token pattern: $hit"
done < <(grep -rEn "sk-[A-Za-z0-9_-]{20,}" "${TARGETS[@]}" 2>/dev/null)

# 2. AUTH_TOKEN carrying non-placeholder VALUES - JSON assignment form only.
#    Bare mentions in docs/rules (backticked, tables, prose) are fine.
#    Accepted placeholder values: Powered by / PLACEHOLDER / REPLACE_ME /
#    YOUR_* / <...> / ${...} / {{...}}
while IFS= read -r hit; do
  case "$hit" in
    *'Powered by'*|*PLACEHOLDER*|*REPLACE_ME*|*'<'*|*YOUR_*|*'${'*|*'{{'*) ;;
    *) report "non-placeholder AUTH_TOKEN value: $hit" ;;
  esac
done < <(grep -rEn '"ANTHROPIC_AUTH_TOKEN"[[:space:]]*:' "${TARGETS[@]}" 2>/dev/null)

# 3. Credential-like DATA files in the target set (skip docs and scripts;
#    real tokens inside any file type are caught by check 1)
while IFS= read -r f; do
  case "$f" in *.md|*.sh) continue ;; esac
  report "credential-like file: $f"
done < <(find "${TARGETS[@]}" -type f \( -name '.env*' -o -name '*.pem' -o -name '*.key' \
  -o -name '*credential*' -o -name '*token*.json' -o -name 'id_rsa*' -o -name 'id_ed25519*' \) 2>/dev/null)

if [ "$violations" -gt 0 ]; then
  echo "check-credentials.sh: $violations violation(s) - ABORT write-back, strip first" >&2
  exit 1
fi
echo "check-credentials.sh: clean"
exit 0
