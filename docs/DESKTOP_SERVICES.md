# Desktop services

The research workers on Nathan's PC run as systemd system services. They keep running after logout and reboot, and they come back after a crash. They do not use the user service manager.

The production units in `deployment/systemd/` are a different set. This page is only the desktop set in `deployment/desktop/`.

## Install

One command, from the repository, after the code is on the machine:

```bash
sudo deployment/desktop/install-services.sh
```

The script refuses to continue unless every database name in `/home/nathan/.config/btis/btis.env` ends in `_test`. It does not print that file. The file must be mode `0600` and `KEY=VALUE` lines (a leading `export` is refused).

It copies the units into `/etc/systemd/system`, reloads systemd, stops the old `setsid` workers, comments launcher lines out of nathan's crontab (the previous crontab is kept under `/home/nathan/.local/state/btis/crontab.backup.<timestamp>`), and starts `btis-desktop.target`.

Running it again updates the units and restarts the target.

## What runs

| Unit | Command | Priority |
| --- | --- | --- |
| `btis-desktop-live.service` | `python -m app.workers.live --collect` | normal |
| `btis-desktop-analytics.service` | `python -m app.workers.analytics --follow` | nice 10, idle I/O, 12G memory, 2G swap |
| `btis-desktop-strategies.service` | `python -m app.workers.strategies --follow` | nice 10, idle I/O |
| `btis-desktop-paper.service` | `python -m app.workers.paper --follow --account <file>` | nice 10, idle I/O |
| `btis-desktop-research.service` | `uvicorn app.api.research:app --host 127.0.0.1 --port 8766` | normal |

The paper account is the single line in `/home/nathan/.config/btis/paper-account`. Paper starts after strategies. Analytics and strategies start after live. None of those orderings is a hard requirement: a stopped live collector does not block the others.

Each unit loads `btis.env` with `EnvironmentFile=` and also sets `BTIS_ENV_FILE`, so the process environment matches a launcher that sourced the file. Logs append to `/home/nathan/.local/state/btis/<name>.log`.

Exit 0, 65, 78, and 79 stay stopped. Any other exit, including a memory-cap kill, retries after 15 seconds and gives up after 5 failures in 10 minutes.

## Status, logs, restart

```bash
systemctl status btis-desktop.target
journalctl -u btis-desktop-paper.service -n 50 --no-pager
tail -f /home/nathan/.local/state/btis/paper.log
```

When the config schema changes, restart every desktop worker together. An old process crashes on a new `config/base.yaml` section.

```bash
sudo systemctl restart btis-desktop.target
```

## Uninstall

```bash
sudo deployment/desktop/uninstall-services.sh
```

That stops and disables the units and deletes them from `/etc/systemd/system`. It does not start the shell launchers. Start those scripts yourself if you want them back, and restore the crontab backup if install commented `@reboot` lines. Do not run the launchers while the systemd units are enabled.
