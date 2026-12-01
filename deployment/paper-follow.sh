#!/bin/sh
# Template for a real-time paper follower. Copy it to ~/.config/btis/paper.sh.
# This file is not installed, and the crontab line in the README is not installed.
# Set BTIS_ROOT to the repository and BTIS_PAPER_ACCOUNT to the account name.
# The database comes from BTIS_PAPER_DATABASE_URL, or BTIS_DATABASE_URL. Its name must end in _test.
set -eu
ROOT="${BTIS_ROOT:-$HOME/Documents/Trading}"
ACCOUNT="${BTIS_PAPER_ACCOUNT:?Set BTIS_PAPER_ACCOUNT to the real-time paper account name}"
mkdir -p "$HOME/.local/state/btis"
cd "$ROOT"
setsid nohup "$ROOT/.venv/bin/python" -m app.workers.paper --follow --account "$ACCOUNT" \
  >> "$HOME/.local/state/btis/paper.log" 2>&1 < /dev/null &
printf '%s\n' "$!" > "$HOME/.local/state/btis/paper.pid"
