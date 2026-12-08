#!/bin/bash
# Remove the BTIS desktop systemd units. Does not start the old shell launchers.
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "btis-desktop: run this with sudo" >&2
  exit 1
fi

units=(
  btis-desktop-live.service
  btis-desktop-analytics.service
  btis-desktop-strategies.service
  btis-desktop-paper.service
  btis-desktop-research.service
  btis-desktop.target
)

systemctl disable --now btis-desktop.target >/dev/null 2>&1 || true
for unit in "${units[@]}"; do
  systemctl disable --now "$unit" >/dev/null 2>&1 || true
  rm -f "/etc/systemd/system/$unit"
done
systemctl daemon-reload
systemctl reset-failed btis-desktop.target >/dev/null 2>&1 || true

echo "btis-desktop: systemd units removed."
echo "The shell launchers in /home/nathan/.config/btis/ were not started."
echo "To use them again, run those scripts yourself."
echo "If install commented crontab lines, restore the newest backup:"
echo "  crontab /home/nathan/.local/state/btis/crontab.backup.<timestamp>"
echo "Do not run the launchers while these systemd units are enabled."
