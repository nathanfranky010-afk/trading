#!/bin/sh
# Dump guarded test databases. A name that does not end in _test is refused.
# Connection settings come from the environment (PGHOST, PGUSER, .pgpass). This
# script does not read or print a password.
set -eu

dir=${BTIS_BACKUP_DIR:-"$HOME/.local/state/btis/backups"}
mkdir -p "$dir"
stamp=$(date -u +%Y%m%dT%H%M%SZ)

if [ "$#" -eq 0 ]; then
  set -- btis_test btis_research_test
fi

for database in "$@"; do
  case "$database" in
    *_test)
      case "$database" in
        *[!A-Za-z0-9_]*)
          echo "database name must be letters, digits, and underscores" >&2
          exit 2
          ;;
      esac
      ;;
    *)
      echo "refusing database that does not end with _test" >&2
      exit 2
      ;;
  esac
  out="$dir/${database}-${stamp}.dump"
  pg_dump -Fc --dbname="$database" --file="$out"
  echo "$out"
done
