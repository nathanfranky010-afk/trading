# Desktop services

The research workers on Nathan's PC run as systemd system services. They keep running after logout and reboot, and they come back after a crash. They do not use the user service manager.

The production units in `deployment/systemd/` are a different set. This page is only the desktop set in `deployment/desktop/`.

## Install

One command, from the repository, after the code is on the machine:

```bash
sudo deployment/desktop/install-services.sh
```

The script refuses to continue unless every database name in `/home/nathan/.config/btis/btis.env` ends in `_test`. It does not print that file. The file must be mode `0600` and `KEY=VALUE` lines (a leading `export` is refused).

It copies the units into `/etc/systemd/system`, reloads systemd, stops the old `setsid` workers, and comments only the `@reboot` lines for `live-collector.sh`, `analytics.sh`, `strategies.sh`, `paper.sh`, and `research.sh`. The `@monthly` `partitions.sh` line is left alone. The previous crontab is kept under `/home/nathan/.local/state/btis/crontab.backup.<timestamp>`. Then it starts `btis-desktop.target`.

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

## A database behind the repository head

These services check the schema before they work. The old shell launchers did not. A database that is behind the migrations fails at startup with `ConfigError`: the database is at revision X and the repository head is Y. Exit 78 does not retry. After five failed starts in ten minutes, systemd also blocks the unit until the failure count is cleared.

Move only that test database forward, using the `btis_migrate` role. Take `BTIS_MIGRATE_DATABASE_URL` and swap the database name for the one in the error, such as `btis_test` or `btis_research_test`. Alembic reads `BTIS_DATABASE_URL`. Never point it at the database named `btis`, and do not use the writer URL.

```bash
cd /home/nathan/Documents/Trading
BTIS_DATABASE_URL=postgresql://btis_migrate@127.0.0.1:5432/btis_research_test \
  .venv/bin/python -m alembic upgrade head
```

Repeat with `btis_test` in place of `btis_research_test`. A merge that adds migrations needs both of those databases migrated before the services start again.

Then clear the start limit and start the unit:

```bash
sudo systemctl reset-failed btis-desktop-research.service
sudo systemctl restart btis-desktop-research.service
```

Use the unit named in the failure. To bring the whole set back after both databases are migrated:

```bash
sudo systemctl reset-failed
sudo systemctl restart btis-desktop.target
```

## Uninstall

```bash
sudo deployment/desktop/uninstall-services.sh
```

That stops and disables the units and deletes them from `/etc/systemd/system`. It does not start the shell launchers. Start those scripts yourself if you want them back, and restore the crontab backup if install commented `@reboot` lines. Do not run the launchers while the systemd units are enabled.
