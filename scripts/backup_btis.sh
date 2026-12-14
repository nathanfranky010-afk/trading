#!/bin/sh
# Dump guarded test databases. A name that does not end in _test is refused.
# BTIS_BACKUP_DATABASE_URL is supplied by the environment (the systemd
# EnvironmentFile). This script does not read a dotenv file and does not print
# the URL. BTIS_BACKUP_KEEP (default 7) is how many dumps to retain per database.
set -eu

dir=${BTIS_BACKUP_DIR:-"$HOME/.local/state/btis/backups"}
keep=${BTIS_BACKUP_KEEP:-7}
mkdir -p "$dir"
stamp=$(date -u +%Y%m%dT%H%M%SZ)

case "$keep" in
  *[!0-9]*|'')
    echo "BTIS_BACKUP_KEEP must be a positive integer" >&2
    exit 2
    ;;
esac
if [ "$keep" -lt 1 ]; then
  echo "BTIS_BACKUP_KEEP must be a positive integer" >&2
  exit 2
fi

if [ -z "${BTIS_BACKUP_DATABASE_URL:-}" ]; then
  echo "BTIS_BACKUP_DATABASE_URL is required" >&2
  exit 2
fi

if [ "$#" -eq 0 ]; then
  set -- btis_test btis_research_test
fi

for database in "$@"; do
  case "$database" in
    *_test) ;;
    *)
      echo "refusing database that does not end with _test" >&2
      exit 2
      ;;
  esac
  case "$database" in
    *[!A-Za-z0-9_]*)
      echo "database name must be letters, digits, and underscores" >&2
      exit 2
      ;;
  esac
  if ! url=$(BTIS_BACKUP_TARGET="$database" python3 -c '
import os
from urllib.parse import urlsplit, urlunsplit
name = os.environ["BTIS_BACKUP_TARGET"]
specific = os.environ.get("BTIS_BACKUP_DATABASE_URL_" + name, "")
base = specific or os.environ.get("BTIS_BACKUP_DATABASE_URL", "")
if not base or not name.endswith("_test"):
    raise SystemExit(2)
parts = urlsplit(base)
database = parts.path.rstrip("/").rsplit("/", 1)[-1]
if specific:
    if database != name:
        raise SystemExit(2)
    print(base)
else:
    print(urlunsplit((parts.scheme, parts.netloc, "/" + name, parts.query, "")))
'); then
    echo "refusing backup URL" >&2
    exit 2
  fi
  out="$dir/${database}-${stamp}.dump"
  pg_dump -Fc --dbname="$url" --file="$out"
  echo "$out"
  find "$dir" -maxdepth 1 -type f -name "${database}-*.dump" -printf '%T@ %p\n' \
    | sort -nr \
    | awk -v keep="$keep" 'NR > keep { sub(/^[^ ]* /, ""); print }' \
    | while read -r old; do
        rm -f "$old"
      done
done
