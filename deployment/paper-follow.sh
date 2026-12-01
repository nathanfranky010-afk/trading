#!/bin/sh
# Template for a real-time paper follower. Copy it to ~/.config/btis/paper.sh.
# This file is not installed, and the crontab line in the README is not installed.
# Set BTIS_ROOT to the repository. The account name is BTIS_PAPER_ACCOUNT, or the single line in
# ~/.config/btis/paper-account written by Setup. The database name must end in _test.
set -eu
ROOT="${BTIS_ROOT:-$HOME/Documents/Trading}"
ACCOUNT="${BTIS_PAPER_ACCOUNT:-}"
if [ -z "$ACCOUNT" ] && [ -f "$HOME/.config/btis/paper-account" ]; then
  ACCOUNT=$(tr -d '[:space:]' < "$HOME/.config/btis/paper-account")
fi
if [ -z "$ACCOUNT" ]; then
  echo "Write the account name to ~/.config/btis/paper-account or set BTIS_PAPER_ACCOUNT." >&2
  exit 78
fi
mkdir -p "$HOME/.local/state/btis"
cd "$ROOT"
setsid nohup "$ROOT/.venv/bin/python" -m app.workers.paper --follow --account "$ACCOUNT" \
  >> "$HOME/.local/state/btis/paper.log" 2>&1 < /dev/null &
printf '%s\n' "$!" > "$HOME/.local/state/btis/paper.pid"
