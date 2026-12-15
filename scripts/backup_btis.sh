#!/bin/sh
# Dump guarded test databases. A name that does not end in _test is refused.
# BTIS_BACKUP_DATABASE_URL is supplied by the environment (the systemd
# EnvironmentFile). This script does not read a dotenv file and does not print
# the URL. The password is written to a mode-600 passfile and is not a pg_dump
# argument. BTIS_BACKUP_KEEP (default 7) is how many dumps to retain per database.
set -eu
umask 077

dir=${BTIS_BACKUP_DIR:-"$HOME/.local/state/btis/backups"}
keep=${BTIS_BACKUP_KEEP:-7}
mkdir -p "$dir"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
passfile=
partial=
final=

dump_child=

stop_dump() {
  if [ -n "$dump_child" ]; then
    kill "$dump_child" 2>/dev/null || true
    wait "$dump_child" 2>/dev/null || true
    dump_child=
  fi
}

cleanup() {
  stop_dump
  if [ -n "$passfile" ]; then
    rm -f "$passfile"
  fi
  if [ -n "$partial" ] && [ ! -f "$final" ]; then
    rm -f "$partial"
  fi
}
trap cleanup EXIT
trap 'cleanup; exit 1' INT TERM

run_dump() {
  # Poll so INT/TERM can run during the dump. A foreground pg_dump would
  # hold the shell until the child exited, and the partial would stay behind.
  "$@" &
  dump_child=$!
  while kill -0 "$dump_child" 2>/dev/null; do
    sleep 0.2
  done
  wait "$dump_child"
  status=$?
  dump_child=
  return "$status"
}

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

runtime=${XDG_RUNTIME_DIR:-}
if [ -n "$runtime" ] && [ -d "$runtime" ]; then
  passfile=$(mktemp "$runtime/btis-backup-pgpass.XXXXXX")
else
  passfile=$(mktemp)
fi
chmod 600 "$passfile"
unset PGPASSWORD
export PGPASSFILE="$passfile"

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
  if ! parsed=$(BTIS_BACKUP_TARGET="$database" BTIS_BACKUP_PASSFILE="$passfile" python3 -c '
import os
import stat
from urllib.parse import parse_qs, unquote, urlsplit

def esc(value):
    return value.replace("\\", "\\\\").replace(":", "\\:")

name = os.environ["BTIS_BACKUP_TARGET"]
specific = os.environ.get("BTIS_BACKUP_DATABASE_URL_" + name, "")
base = specific or os.environ.get("BTIS_BACKUP_DATABASE_URL", "")
if base.startswith("postgresql+psycopg://"):
    base = "postgresql://" + base[len("postgresql+psycopg://"):]
if not base or not name.endswith("_test"):
    raise SystemExit(2)
parts = urlsplit(base)
database = (parts.path or "").rstrip("/").rsplit("/", 1)[-1]
if specific and database != name:
    raise SystemExit(2)
host = parts.hostname or ""
port = str(parts.port or 5432)
user = unquote(parts.username or "")
password = unquote(parts.password or "")
sslmode = parse_qs(parts.query).get("sslmode", [""])[0]
path = os.environ["BTIS_BACKUP_PASSFILE"]
with open(path, "w", encoding="utf-8") as handle:
    handle.write(":".join((esc(host), port, esc(name), esc(user), esc(password))) + "\n")
os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
print(host)
print(port)
print(user)
print(sslmode)
'); then
    echo "refusing backup URL" >&2
    exit 2
  fi
  host=$(printf '%s\n' "$parsed" | sed -n '1p')
  port=$(printf '%s\n' "$parsed" | sed -n '2p')
  user=$(printf '%s\n' "$parsed" | sed -n '3p')
  sslmode=$(printf '%s\n' "$parsed" | sed -n '4p')
  if [ -n "$sslmode" ]; then
    PGSSLMODE=$sslmode
    export PGSSLMODE
  fi
  partial="$dir/${database}-${stamp}.dump.partial"
  final="$dir/${database}-${stamp}.dump"
  rm -f "$partial"
  if [ -n "$host" ]; then
    run_dump pg_dump -Fc --host "$host" --port "$port" --username "$user" --dbname "$database" --file "$partial"
  else
    run_dump pg_dump -Fc --port "$port" --username "$user" --dbname "$database" --file "$partial"
  fi
  chmod 600 "$partial"
  mv "$partial" "$final"
  echo "$final"
  find "$dir" -maxdepth 1 -type f -name "${database}-*.dump" -printf '%T@ %p\n' \
    | sort -nr \
    | awk -v keep="$keep" 'NR > keep { sub(/^[^ ]* /, ""); print }' \
    | while read -r old; do
        rm -f "$old"
      done
done
