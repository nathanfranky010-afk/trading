#!/bin/sh
# Print the pg_dump command. The dump runs only when BTIS_BACKUP_EXECUTE=1.
set -eu
database=${1:-}
case "$database" in
  ""|*[!A-Za-z0-9_]*)
    echo "usage: backup_btis.sh DATABASE" >&2
    exit 2
    ;;
esac
echo "pg_dump -Fc --dbname=${database}"
if [ "${BTIS_BACKUP_EXECUTE:-}" != "1" ]; then
  exit 0
fi
exec pg_dump -Fc --dbname="$database"
