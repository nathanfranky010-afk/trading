#!/bin/bash
# Start paper follow for the account named in the desktop account file.
# The file is one line. This script does not print it.
set -euo pipefail

account_file=/home/nathan/.config/btis/paper-account
repo=/home/nathan/Documents/Trading

if [[ ! -f "$account_file" ]]; then
  echo "paper account file is missing" >&2
  exit 78
fi

account=$(tr -d '[:space:]' <"$account_file")
if [[ -z "$account" || "$account" == *"/"* || "$account" == *":"* ]]; then
  echo "paper account file must be one plain name" >&2
  exit 78
fi

exec "$repo/.venv/bin/python" -m app.workers.paper --follow --account "$account"
