#!/bin/bash
# Install BTIS desktop workers as systemd system services.
# Run once, as root: sudo deployment/desktop/install-services.sh
# The environment file is never printed.
set -euo pipefail

repo=/home/nathan/Documents/Trading
unit_dir="$repo/deployment/desktop"
env_file=/home/nathan/.config/btis/btis.env
state_dir=/home/nathan/.local/state/btis
account_file=/home/nathan/.config/btis/paper-account
owner=nathan

units=(
  btis-desktop-live.service
  btis-desktop-analytics.service
  btis-desktop-strategies.service
  btis-desktop-paper.service
  btis-desktop-research.service
  btis-desktop.target
)

if [[ "${1:-}" == "--check-only" ]]; then
  env_file=${BTIS_DESKTOP_ENV_FILE:-$env_file}
  account_file=${BTIS_DESKTOP_ACCOUNT_FILE:-$account_file}
  check_only=1
else
  check_only=0
fi

die() {
  echo "btis-desktop: $*" >&2
  exit 1
}

check_env() {
  local path=$1
  python3 - "$path" <<'PY'
import stat
import sys
from pathlib import Path
from urllib.parse import urlparse

path = Path(sys.argv[1])
if not path.is_file():
    sys.exit("environment file is missing")
mode = path.stat().st_mode
if mode & 0o077:
    sys.exit("environment file is readable by group or others")
text = path.read_text()
url_keys = {
    "BTIS_DATABASE_URL",
    "BTIS_DATABASE_URL_READER",
    "BTIS_RESEARCH_DATABASE_URL",
    "BTIS_PAPER_DATABASE_URL",
    "BTIS_LIVE_READ_DATABASE_URL",
    "BTIS_TEST_DATABASE_URL",
}
names = []
for line in text.splitlines():
    raw = line.strip()
    if not raw or raw.startswith("#") or raw.startswith(";"):
        continue
    if raw.startswith("export ") or "=" not in raw:
        sys.exit("environment file must be KEY=VALUE lines, not shell script")
    key, value = raw.split("=", 1)
    if not key.isidentifier():
        sys.exit("environment file must be KEY=VALUE lines, not shell script")
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1]
    if key in url_keys and value:
        name = urlparse(value).path.lstrip("/").split("?", 1)[0]
        if name:
            names.append(name)
if not names:
    sys.exit("environment file has no database URL")
for name in names:
    if name == "btis" or not name.endswith("_test"):
        sys.exit(f"refusing install: database name {name!r} must end with _test and must not be btis")
PY
}

check_account() {
  local path=$1
  if [[ ! -f "$path" ]]; then
    die "paper account file is missing"
  fi
  local account
  account=$(tr -d '[:space:]' <"$path")
  if [[ -z "$account" || "$account" == *"/"* || "$account" == *":"* ]]; then
    die "paper account file must be one plain name"
  fi
}

legacy_pids() {
  pgrep -u "$owner" -f 'python[0-9.]* -m app\.workers\.(live|analytics|strategies|paper)([[:space:]]|$)|uvicorn app\.api\.research' || true
}

stop_legacy() {
  local pids
  pids=$(legacy_pids)
  if [[ -z "$pids" ]]; then
    echo "btis-desktop: no launcher workers were running"
    return 0
  fi
  # shellcheck disable=SC2086
  kill -TERM $pids || true
  local _i
  for _i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
    pids=$(legacy_pids)
    if [[ -z "$pids" ]]; then
      echo "btis-desktop: launcher workers stopped"
      return 0
    fi
    sleep 1
  done
  pids=$(legacy_pids)
  if [[ -n "$pids" ]]; then
    # shellcheck disable=SC2086
    kill -KILL $pids || true
    sleep 1
  fi
  if [[ -n "$(legacy_pids)" ]]; then
    die "launcher workers are still running"
  fi
  echo "btis-desktop: launcher workers killed after they ignored SIGTERM"
}

comment_reboot_cron() {
  local current backup edited count
  current=$(mktemp)
  if ! crontab -u "$owner" -l >"$current" 2>/dev/null; then
    rm -f "$current"
    echo "btis-desktop: nathan has no crontab"
    return 0
  fi
  backup="$state_dir/crontab.backup.$(date +%Y%m%d%H%M%S)"
  cp "$current" "$backup"
  chown "$owner:$owner" "$backup"
  chmod 600 "$backup"
  edited=$(mktemp)
  count=$(python3 - "$current" "$edited" <<'PY'
import sys
source, dest = sys.argv[1], sys.argv[2]
changed = 0
out = []
for line in open(source):
    body = line.lstrip()
    if body.startswith("#"):
        out.append(line)
        continue
    if ".config/btis/" in line or "app.workers." in line or "app.api.research" in line:
        out.append("# btis-desktop: disabled so systemd is the only copy\n# " + line)
        changed += 1
    else:
        out.append(line)
open(dest, "w").writelines(out)
print(changed)
PY
)
  if [[ "$count" != "0" ]]; then
    crontab -u "$owner" "$edited"
    echo "btis-desktop: commented $count crontab lines; backup $backup"
  else
    rm -f "$backup"
    echo "btis-desktop: crontab has no launcher lines"
  fi
  rm -f "$current" "$edited"
}

check_env "$env_file"
check_account "$account_file"
if [[ "$check_only" -eq 1 ]]; then
  echo "btis-desktop: environment file accepted"
  exit 0
fi

if [[ "$(id -u)" -ne 0 ]]; then
  die "run this with sudo"
fi

install -d -o "$owner" -g "$owner" -m 0750 "$state_dir"
for name in live analytics strategies paper research; do
  if [[ ! -e "$state_dir/$name.log" ]]; then
    install -o "$owner" -g "$owner" -m 0640 /dev/null "$state_dir/$name.log"
  fi
done

for unit in "${units[@]}"; do
  install -m 0644 "$unit_dir/$unit" "/etc/systemd/system/$unit"
done
chmod 0755 "$unit_dir/paper-exec.sh"
systemctl daemon-reload
stop_legacy
comment_reboot_cron

systemctl enable btis-desktop.target
for unit in "${units[@]}"; do
  if [[ "$unit" == *.service ]]; then
    systemctl enable "$unit"
  fi
done
systemctl restart btis-desktop.target
echo "btis-desktop: target started"
systemctl --no-pager --full status btis-desktop.target || true
