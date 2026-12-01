#!/bin/sh
# Template for monthly partition maintenance. Copy it to ~/.config/btis/partitions.sh.
# This file is not installed, and the crontab line is not installed.
# Set BTIS_ROOT and BTIS_MIGRATE_DATABASE_URL in the environment that runs it.
# The URL must be the btis_migrate role. Do not use btis_writer. Do not grant CREATE to btis_writer.
# The database name must end in _test unless this is an approved production run.
set -eu
ROOT="${BTIS_ROOT:-$HOME/Documents/Trading}"
if [ -z "${BTIS_MIGRATE_DATABASE_URL:-}" ]; then
  echo "Set BTIS_MIGRATE_DATABASE_URL to the btis_migrate role." >&2
  exit 78
fi
cd "$ROOT"
exec "$ROOT/.venv/bin/python" -m app.workers.partitions
