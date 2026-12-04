#!/usr/bin/env bash
# `claude plugin validate <dir>` held to --strict but for the one warning the plugin keeps on
# purpose: files in bin/ (claude.ai refuses a plugin with them; Claude Code puts bin/ on PATH,
# which is how `dl` runs). A failed validation or any other warning fails. DECISIONS D24.
# Usage: tools/validate.sh <plugin or marketplace folder>. Test: tests/test_validate_script.py.
set -uo pipefail
KNOWN="bin: claude.ai refuses a plugin with files in its bin/ folder"
out=$(claude plugin validate "$1" 2>&1)
rc=$?
printf '%s\n' "$out"
[ "$rc" -eq 0 ] || exit "$rc"
# The warnings block: from "Found N warning(s):" to the next section; the plugin directory's own
# checks ("Found N plugin directory warning") do not change the result and are not read.
warnings=$(printf '%s\n' "$out" | awk '
  /^⚠ Found [0-9]+ warnings?:/ { on = 1; next }
  /^[^ \t]/ { on = 0 }
  on && /^  ❯ / { print }')
other=$(printf '%s\n' "$warnings" | grep -vF "$KNOWN" | grep .)
if [ -n "$other" ]; then
  printf 'validate: a warning besides the known bin/ one:\n%s\n' "$other"
  exit 1
fi
