#!/usr/bin/env bash
# Fast progressive-disclosure memory search powered by ripgrep (rg).
set -euo pipefail

MEM_ROOT="${AGENT_MEMORY_ROOT:-$HOME/.agents/memory}"
RG_BIN="$(command -v rg || echo /opt/homebrew/bin/rg)"

if [ $# -lt 1 ]; then
  echo "Usage: search_memory.sh <pattern> [extra rg args...]" >&2
  exit 2
fi

PATTERN="$1"
shift

exec "$RG_BIN" -n -S --heading -C 1 "$@" -- "$PATTERN" \
  "$MEM_ROOT/rollout_summaries" \
  "$MEM_ROOT/extensions/ad_hoc/notes"
