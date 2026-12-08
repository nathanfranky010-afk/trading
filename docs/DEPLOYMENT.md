# Deployment

Target: one Ubuntu 22.04 host, system units in `/etc/systemd/system`, local PostgreSQL 14, and a dedicated `btis` account that is not a sudoer and not a PostgreSQL superuser. The unit files live in `deployment/systemd/` and are not installed. Installation steps are in `DEPLOYMENT_RUNBOOK.md`, and what was verified is in `DEPLOYMENT_READINESS.md`.

The desktop PC uses a separate set in `deployment/desktop/`. Those units run as `nathan` and are installed with `sudo deployment/desktop/install-services.sh`. See `DESKTOP_SERVICES.md`. They do not replace the production units.

## Processes

| Unit | Command | Kind | Restart |
| --- | --- | --- | --- |
| `btis-live.service` | `python -m app.workers.live --collect` | long-running | `on-failure` after 15 s, at most 5 starts in 10 min |
| `btis-analytics.service` | `app.workers.analytics --run`, then `app.workers.strategies --run` | oneshot, started by `btis-analytics.timer` | the next timer run. Strategies runs only after analytics exits 0 |
| `btis-analytics.timer` | 5 minutes after the previous pass ends (`OnUnitInactiveSec=5min`) | timer | |
| `btis-health.service` | `python -m app.monitoring.health --disk-path /var/lib/postgresql` | oneshot, started by `btis-health.timer` | the next timer run |
| `btis-health.timer` | every minute | timer | |
| `btis-research.service` | `uvicorn app.api.research:app --host 127.0.0.1 --port 8766` | long-running | `on-failure` after 10 s |
| `btis-api.service` | `uvicorn app.api.main:app --host 127.0.0.1 --port 8080` (reader role) | long-running | `on-failure` after 10 s |
| `btis-backfill@START-END.service` | `python -m app.workers.backfill range START-END` | long-running until the job completes | `on-failure` after 60 s, at most 5 starts per hour |
| `btis-backfill-gap.service` | `python -m app.workers.backfill gap` | oneshot, manual, stops `btis-live` while it runs | none |
| `btis.target` | wants live, research, API and both timers | target | |

Every unit runs as `User=btis`, `Group=btis`, and sets:

- `BTIS_ENV_FILE=/etc/btis/btis.env`, `BTIS_SERVICE=1`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH` to the repository;
- `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome=read-only`, `PrivateTmp`, `PrivateDevices`, and the kernel and cgroup protections;
- `KillSignal=SIGTERM`, `TimeoutStopSec=30`;
- `Requires=postgresql.service` for the writers and web apps.

Nothing writes to the filesystem. Logs go to the journal. `Nice=10` and `CPUQuota=50%` on backfill and analytics keep them from starving `btis-live`.

## Modes and environment

The service environment file is `/etc/btis/btis.env`, owned by `btis` with mode `0600`. Templates are `deployment/env/btis-test.env.example` and `btis-production.env.example`. A service refuses to start when:

- `BTIS_ENV_FILE` is unset, missing, readable by group or others, or points at the project `.env`;
- `BTIS_MODE` is not `test` or `production`;
- in `test` mode, any configured database name does not end in `_test`;
- in `production` mode, `BTIS_PRODUCTION_APPROVED=yes` is absent or any database name ends in `_test`.

A manual command run from a shell without `BTIS_MODE` is held to test mode, so it accepts only `_test` databases.

## Exit codes

| Code | Meaning | systemd |
| --- | --- | --- |
| 0 | Done, stopped by `SIGTERM`/`SIGINT`, or a oneshot found its lock held | no restart |
| 1 | Unclassified failure, or a health alert (`btis-health`) | `on-failure` restart, bounded by the start limit |
| 65 | Data conflict: a stored block with another hash, or a parent mismatch | `RestartPreventExitStatus`, no restart |
| 75 | Temporary: database unreachable, lock held by another live collector | restart after `RestartSec` |
| 78 | Configuration: mode, environment file, missing variable, schema behind head | `RestartPreventExitStatus`, no restart |
| 79 | Runtime unsupported: the executing spec has no parser suite | `RestartPreventExitStatus`, no restart |

Chain errors (closed socket, timeout, endpoint rate limits) do not exit. The live and backfill workers reconnect in-process after 15 s, doubling to at most 10 minutes. The delay starts over after a run that stored at least one block or lasted 10 minutes.

## Startup checks

Before any work, each service checks the environment file and mode, then pings each database with `SELECT 1` (5-second connect timeout) and compares `alembic_version` with the repository head. Nothing is written. The collectors then connect to the chain. The connection reports the head spec and stays open when that spec has no profile. `assemble` refuses a block whose own runtime has no profile. The web apps run the same checks at import when `BTIS_SERVICE=1`.

## Single instance

Each writer holds a PostgreSQL session advisory lock for its lifetime (`app/database/locks.py`): `live_blocks` for `btis-live` and `backfill gap`, `backfill_range` for range jobs, `analytics`, and `strategies`. A second live collector exits 75. A second analytics or strategy pass logs the skip and exits 0.

## Collector recovery

- On start, `btis-live` fills from its checkpoint to the finalized head in batches of 24, then subscribes. Each block commits with its checkpoint, so a stop at any point resumes at the next height and a rerun writes no duplicates.
- A header more than 30 blocks above the checkpoint runs the same catch-up instead of stopping.
- Runtime labels come from `System.LastRuntimeUpgrade` per block, and an unsupported spec is recorded in `system_health` before the exit with 79.

## Historical backfill

`backfill range START-END` creates or resumes the `collection_jobs` row for exactly that range (source `archive`, kind `blocks`). The job's cursor and its `backfill_<id>` checkpoint advance with every committed block. The end must be at or below the live checkpoint. Stored neighbors must agree on parent hashes. The job is marked `blocked` on an unsupported runtime (exit 79) or a conflicting hash (exit 65), and `paused` while the chain is unavailable. `backfill status` lists the jobs.

## Health and alerts

`btis-live` writes a `system_health` row (process `live`) at most every 30 seconds, including during catch-up, and one with `chain_connected=false` when the chain drops. `btis-health` reads stored state only, writes one row with process `health`, and logs one JSON warning per alert:

| Alert | Condition |
| --- | --- |
| `live_heartbeat_missing` / `live_heartbeat_stale` | no live heartbeat, or none for 90 seconds |
| `chain_disconnected` | the latest heartbeat reported no chain connection |
| `lag` | more than 10 blocks behind the finalized head |
| `checkpoint_stalled` | the live checkpoint unchanged for 3 minutes |
| `database_down` | `SELECT 1` failed; nothing is written |
| `disk_low` | under 20 GB free on the checked path |
| `job_blocked` | any `collection_jobs` row with status `blocked` |
| `runtime_unsupported` | the latest live heartbeat names `RuntimeUnsupported` |

The unit exits 1 when any alert is raised, so `systemctl --failed` and `journalctl -u btis-health` show it. No mail or chat destination is configured.

## Logging

JSON lines on stdout, collected by journald. Records carry `process_role`, `mode`, `stream`, `job_id`, `height`, `head`, `spec_version`, `lag_blocks`, `status`, `alert`, `exit_code` and `error_class` when known. Database URLs and secrets are redacted. Extrinsic hashes and public SS58 addresses are included.

## Shutdown

systemd sends `SIGTERM` and waits 30 seconds. The worker cancels its task: the open block's transaction is committed whole or rolled back, the checkpoint stays on the last committed block, the websocket closes, the advisory lock is released, and the exit code is 0.

## Backup and recovery

- Nightly `pg_dump -Fc` of the production database to a local directory outside the PostgreSQL data directory, kept 7 days. `scripts/backup_btis.sh` prints `pg_dump -Fc --dbname=<name>` and runs it only with `BTIS_BACKUP_EXECUTE=1`.
- Restore drill: create a scratch database, restore, and check that stored block parent hashes form a single chain.
- Collector recovery is the checkpoint, not the backup. A restored database resumes from `collection_checkpoints`.
- Partition detach is the retention tool. Raw events and extrinsics are kept, and nothing is dropped automatically.

## What is not in the deployment

No public bind, TLS terminator, container image, chain node, mail or chat alerts, or trading. `execution_enabled` stays false. The host uses the public Finney and archive endpoints.
