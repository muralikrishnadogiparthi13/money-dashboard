#!/bin/bash
# Pre-commit privacy check. Blocks:
#   1. any staged file that holds personal data (data/, demo output, dashboard, logs, history);
#   2. any staged text that matches a line in .private-patterns (a local, never-committed list
#      of your own names, emails, account numbers and amounts; one case-insensitive pattern per line).
# Run by hand on the whole tree with: scripts/check-private.sh --all
# Also installed as the commit-msg hook (--msg <file>) to scan commit messages.
set -uo pipefail
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
# commit-msg hook mode: scan the message text only
if [ "${1:-}" = "--msg" ]; then
  [ -s .private-patterns ] || exit 0
  PATS="$(grep -v '^[[:space:]]*#' .private-patterns | sed '/^[[:space:]]*$/d')"
  [ -n "$PATS" ] || exit 0
  if grep -v '^#' "$2" | grep -i -q -F -f <(printf '%s\n' "$PATS"); then
    echo "BLOCKED: the commit message matches .private-patterns."; exit 1
  fi
  exit 0
fi
if [ "${1:-}" = "--all" ]; then
  FILES="$(git ls-files; git ls-files --others --exclude-standard)"
else
  FILES="$(git diff --cached --name-only --diff-filter=ACMR)"
fi
fail=0
while IFS= read -r f; do
  [ -z "$f" ] && continue
  case "$f" in
    data/*|demo/*|logs/*|dashboard.html|*history.csv|*latest.json|*.app/*|.private-patterns|*holdings.json|*plan.json)
      echo "BLOCKED: $f holds personal data and must never be committed."; fail=1 ;;
  esac
done <<< "$FILES"
if [ -s .private-patterns ]; then
  PATS="$(grep -v '^[[:space:]]*#' .private-patterns | sed '/^[[:space:]]*$/d')"
  if [ -n "$PATS" ]; then
    while IFS= read -r f; do
      { [ -z "$f" ] || [ ! -f "$f" ]; } && continue
      if [ "${1:-}" = "--all" ]; then content="$(cat "$f")"; else content="$(git show ":$f" 2>/dev/null)"; fi
      hits="$(printf '%s' "$content" | grep -i -n -F -f <(printf '%s\n' "$PATS") | head -5)"
      if [ -n "$hits" ]; then echo "BLOCKED: $f matches .private-patterns:"; echo "$hits" | sed 's/^/    /'; fail=1; fi
    done <<< "$FILES"
  fi
fi
[ $fail -eq 0 ] || { echo; echo "Commit stopped by scripts/check-private.sh."; exit 1; }
echo "Privacy check passed."
