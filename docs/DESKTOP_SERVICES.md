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

## Daily operations and paper statement

Run the [daily reporter](../app/monitoring/daily.py) with the project Python environment. Supply the numeric paper account ID, not a wallet address. This example uses account 7:

```bash
python -m app.monitoring.daily --account-id 7 --output-dir reports/desktop
```

Each invocation reports the last completed UTC day and its predecessor. Use `--date YYYY-MM-DD` to select a historical day. With no output directory the report goes to stdout. With a directory the reporter publishes a complete, private JSON file whose name includes the UTC day, account ID and generation timestamp; it does not overwrite an existing report. This is also the command to run from an existing daily job after midnight UTC. No service or schedule is installed by the reporter.

The warehouse uses the existing live-read URL selection; set `BTIS_LIVE_READ_DATABASE_URL` to the desktop collector store if a separate research copy exists. The paper side uses `BTIS_PAPER_DATABASE_URL` or `BTIS_DATABASE_URL`, falling back to the read store only when the paper URL is unset. Both must be PostgreSQL test stores with names ending in `_test`; use reader credentials. Each source uses a repeatable, server-enforced read-only transaction. Sources do not share a distributed snapshot. There are no RPC calls, migrations, incident inserts, service restarts or order submissions.

### Reading a report

| Section | What the evidence establishes |
| --- | --- |
| `host_at_collection` | Current system-manager state, monotonic active uptime and systemd's restart counter for each of the five units. These are not reconstructed historical observations. |
| `sources.warehouse.at_collection` | The latest fresh, connected collector sample's finalized chain head, committed height and lag. The largest stored block is not a substitute for a chain observation. |
| `current`, `prior` | Half-open UTC intervals: start included, end excluded. Integer metrics have a source (record key or reproducible selector). Counts describe **recorded** events, not activity outside the store. A JSON `null` means unavailable or inapplicable. |
| `services` inside each interval | Errors, exception records, observed connection failures, the last successful heartbeat and time from first observed DB failure to first confirmed success. Counts from a nonempty timestamped log can be zero; a missing, silent or untimed log cannot prove zero errors. Untimed Uvicorn text is not a research heartbeat. Logs are read from the current retained files in `--log-dir`; raw messages and credentials are not exported. |
| `warehouse` inside each interval | Collector/strategy and per-stream analytics lags, block arrivals delayed more than 180 seconds, observed gaps within the stored range and between independently sampled finalized heads, and retained quotes flagged stale. Signal generation uses the strategy run's evaluation clock; validation uses dated validation events, not today's mutable signal status. |
| `paper` inside each interval | One account only. Orders and fills use the recorded order time; a persisted worker attempt with no matching order in that period is also counted. SELL includes REDUCE. A blocked re-entry is not a violation: only a fill at/before the last full exit or inside the report cooldown is flagged. An existing holding in the same lifecycle is a scale-in. |
| `delta_current_minus_prior` | Current minus prior for numeric metrics and log counters, plus alert state transitions. If either operand is unknown, the delta stays unknown. |

**Accounting.** Cash, equity and P&L are integer TAO rao; each lifecycle's alpha balance stays in its own alpha rao. The opening deposit, later deposits/withdrawals, and actual gross debits/net proceeds are replayed through the [existing ledger](../app/backtesting/accounting/ledger.py). Fees and execution slippage already reflected in receipts are not charged a second time. A protected reserve is computed from opening capital and a verified percentage policy; its source identifies the worker version or last evidenced decision, not a claim about unobserved policy changes. Available cash subtracts evidenced pending **BUY** holds, not alpha-denominated sells. It is not a trade authorization or the amount spendable above the reserve. Without a dated hold/settlement or with an ambiguous historical release, available cash is unknown.

An open position needs an exact-size net alpha-to-TAO quote for its active lifecycle and the fresh finalized head. A missing, stale, future-dated, wrong-size or nonfinite quote withholds equity, unrealized P&L and concentration, while journal cash and realized P&L remain reportable. Inspect `marks[].withheld_reason` and the quote key. Net P&L is equity minus net contributions; period P&L is the difference of those net marks. Reported drawdown uses observed boundary marks and fully flat journal states, **not** an intraday maximum. Concentration is the largest subnet liquidation value divided by equity; turnover is gross buy debits plus net sell proceeds divided by opening equity. Ratios are floored in basis points (10,000 = 100%).

Closed flat-to-flat cycles reconcile across netuid, opening strategy/version, holding duration in blocks and observed opening regime. Unknown labels remain an explicit bucket. The expectancy numerator is the sum of closed-cycle net P&L; its denominator is the number of cycles. No closures means no expectancy estimate. Entry IDs, quote keys and the regime row ID allow a cycle to be checked.

The report policy defaults to 900 cooldown blocks, a 10,000 bp turnover alert and a 2,500 bp concentration alert. Set `--cooldown-blocks` to the historical policy being audited; the reporter does not infer it from today's worker configuration. Override alert thresholds with `--turnover-alert-bps` and `--concentration-alert-bps`. Alerts are informational (`triggered`, `clear`, `unknown`). Exit code 0 means the two stores were read and the current account journal reconstructed, **not** that every metric is known or every alert clear; 1 means a partial report; 2 means invalid input or an output error. Mutable checkpoints, overwritten quote versions and rotated logs cannot be recovered if no historical evidence remains.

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
