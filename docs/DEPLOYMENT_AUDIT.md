# Unattended operation — audit and implementation plan

Date: 2026-11-21. Read-only audit. No unit was installed, no service was started, and no file outside the repository was changed. Host: Ubuntu 22.04 with systemd as PID 1, `systemd-analyze` available, `postgresql.service` enabled and active, 325 GB free.

## 1. Unit files today (`deployment/systemd/`)

| Unit | Finding |
| --- | --- |
| all four | `After=postgresql.service` without `Requires=` or `Wants=`, and no `network-online.target`. No `User=`, so a system unit would run as root. No sandboxing (`NoNewPrivileges`, `ProtectSystem`, `PrivateTmp`). No `StartLimitIntervalSec`/`StartLimitBurst`, and no `RestartPreventExitStatus`. A configuration error or an unsupported runtime would restart forever every 5–15 seconds |
| all four | `EnvironmentFile=/etc/btis/btis.env`, but `WorkingDirectory` is the project, and `load_config` reads `./.env` when `BTIS_ENV_FILE` is unset. The project `.env` sets `BTIS_DATABASE_URL` to **production `btis`**. Any variable missing from the unit's environment file falls back to that file |
| `btis-live` | The comment "spec 492 is unsupported" is stale. `--collect` raises `QualityError` when it restarts after more than 30 missed blocks (`MAX_GAP`), so recovery after downtime fails and loops |
| `btis-backfill` | Runs the stub, which logs a line and exits 0 |
| `btis-analytics` | Runs without `--run`, so it only checks its configuration. It is a long-running `simple` service with no timer, so the pass would never repeat. The strategy pass (`app.workers.strategies --run`) is not scheduled |
| `btis-api` | `app.api.main:app` on 8080 is the JSON read API. The research site you use (`app.api.research:app`, port 8766, sign-in) has no unit |

## 2. Workers and runtime behavior

| Area | Finding |
| --- | --- |
| Environment | `.env` is mode 0600. It holds five database URLs (production writer, reader, and migrate; test migrate and reader) and the auth secret. There is no test-mode writer URL and no setting that says which mode a process is in |
| Database isolation | Nothing stops a worker that writes from opening `btis` when test mode was intended. The research site already reads `BTIS_RESEARCH_DATABASE_URL`, else `BTIS_TEST_DATABASE_URL` |
| Single instance | Nothing prevents two collectors on one database. That happened on 2026-11-20 and caused `tuple concurrently updated` errors |
| Checkpoints | `collection_checkpoints.live_blocks` moves in the same transaction as each block, so it is already persistent. A historical job has `collection_jobs` and the `backfill_<id>` stream, but only the header-only walker in `app/collectors/historical/archive.py` uses them |
| Idempotence | `stage_block` returns `duplicate` for a stored hash. `ingest` rewinds on a parent mismatch. The analytics passes skip stored rows and keep per-stream checkpoints. These hold for single runs. Concurrent runs are not locked |
| Backfill | The working logic is `/tmp/btis_backfill_collect.py`, outside the repository. It runs a parallel `assemble`, then sequential `ingest` from the live checkpoint to the head |
| Shutdown | No signal handler. Python's default `SIGTERM` action kills the process without running `finally`. PostgreSQL rolls back the open block, so the checkpoint stays correct, but the websocket is not closed and nothing is logged |
| Health | `system_health` is written only on a runtime rejection and by `app.monitoring.health.main` (database ping only). The 30-second heartbeat and the alert conditions in `DEPLOYMENT.md` are not implemented |
| Logging | JSON lines on stdout with redaction, which journald captures. No height, spec, or stream fields |
| Exit codes | Every failure exits 1, so systemd cannot tell "fix the config" from "the network blipped" |
| Startup checks | `connect()` checks the chain spec. Nothing checks the migration revision, the database name for the mode, or `BTIS_AUTH_SECRET` before the web app starts |
| Unsupported runtime | Refused at connect and per block (`RuntimeUnsupported`). This must stay, and it must not restart in a loop |
| Real money | `execution_enabled=false`. No worker signs or submits |

## 3. Plan

### A. Modes and environment

- New required setting `BTIS_MODE=test|production` for every writing worker.
  - `test`: the database name must end in `_test`.
  - `production`: needs `BTIS_PRODUCTION_APPROVED=yes` and a name that does not end in `_test`. Without the approval value, the worker exits with the configuration code and does not restart.
- Units set `BTIS_ENV_FILE=/etc/btis/btis.env`, so the project `.env` is never read by a service.
- Templates `deployment/env/btis-test.env.example` and `btis-production.env.example`. They have placeholders only, and no existing environment file is touched. Test mode uses `btis_writer` on `btis_test`.

### B. Exit codes and restart policy

| Code | Meaning | systemd |
| --- | --- | --- |
| 0 | Done, or another instance holds the lock (one-shot jobs) | no restart |
| 75 | Temporary: database or chain unreachable, lock held (long-running) | restart after `RestartSec`, at most 5 starts in 10 minutes |
| 78 | Configuration: bad mode, missing variable, schema behind head | `RestartPreventExitStatus`, no restart |
| 79 | Runtime unsupported | `RestartPreventExitStatus`, no restart |

### C. Startup checks (`app/workers/service.py`)

Run in this order before any work. Each prints one JSON line.

1. Configuration loads, and the mode matches the database name.
2. A database ping with a 5-second connect timeout.
3. `alembic_version` equals the repository head.
4. Web apps only: `BTIS_AUTH_SECRET` is present.
5. Collectors only: the chain connects and the head spec is supported.

The ping is `SELECT 1`, the revision read is a single `SELECT`, and nothing is written.

### D. Single-instance locks

`pg_try_advisory_lock` on a fixed key per role (live, backfill job, analytics), held for the process lifetime.

### E. Collector

- On start, it catches up from the checkpoint to the head with the shared backfill code, then subscribes. This removes the `MAX_GAP` restart loop.
- A health row every 30 seconds: chain connected, finalized height, committed height, lag, last error.
- `SIGTERM` and `SIGINT` cancel the task. The open block's transaction commits fully or rolls back, the websocket closes, and the exit code is 0.

### F. Backfill worker (`btis-backfill`)

- `gap` catches up the live checkpoint to the head, then exits. It is the permanent version of the `/tmp` script.
- `range --from A --to B` backfills a historical range below or between stored blocks.
  - It creates or resumes a `collection_jobs` row, and its `backfill_<id>` checkpoint moves with each block.
  - Parent hashes are checked against stored neighbors.
  - Labels come from `LastRuntimeUpgrade`.
  - An unsupported runtime marks the job `blocked` and exits 79.
- Both write through `assemble` and `stage_block`, so a rerun writes no duplicates.
- `status` lists the jobs.

### G. Analytics schedule

- `btis-analytics.service` becomes `Type=oneshot`. It runs `app.workers.analytics --run`, then `app.workers.strategies --run`.
- `btis-analytics.timer` runs it every 5 minutes (`OnUnitInactiveSec=5min`; `Persistent=` applies only to calendar timers, so `OnBootSec=2min` covers a reboot). systemd never starts a second copy while one is running, and the advisory lock covers manual runs.

### H. Monitoring

- `btis-health` (`app.monitoring.health`) checks the conditions in `DEPLOYMENT.md`: disconnected, lag, stalled checkpoint, database ping, disk, a blocked job, and an unsupported runtime. It writes one sample and logs one JSON alert per breached condition, and its exit code is nonzero on an alert.
- `btis-health.timer` runs it every minute. No mail or chat destination is added.

### I. Units

- `btis-live`, `btis-backfill@.service` (an instance per job kind), `btis-analytics.service` plus `.timer`, `btis-health.service` plus `.timer`, `btis-research.service` (port 8766), and `btis-api.service` (8080, reader).
- Settings for all of them:
  - `User=`/`Group=`;
  - `Requires=postgresql.service`, `Wants=network-online.target`;
  - `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome=read-only`, `PrivateTmp`; logs go to the journal, so no path is writable;
  - `KillSignal=SIGTERM`, `TimeoutStopSec=30`.
- `btis.target` groups them.

### J. Tests (no sudo, no install)

- `systemd-analyze verify` on copies of the units, with paths rewritten to the repository.
- Exit-code mapping, and the mode guard (`test` against `btis`, `production` without approval).
- Preflight with an unreachable database and a schema behind head.
- The advisory lock refuses a second instance.
- Collector catch-up across a gap larger than 30, then the subscription. This uses the captured transition fixtures with a replay reader.
- Backfill `range` resume after a stop mid-range, a rerun with no duplicates, and an unsupported spec marking the job blocked.
- `SIGTERM` to a subprocess collector on the replay reader: exit 0, and the checkpoint equals the last committed block.
- Startup of the research and API apps.
- The analytics oneshot with the lock held exits 0.
- The existing safe suite.

### K. Docs

- `docs/DEPLOYMENT.md`, rewritten to match.
- `docs/DEPLOYMENT_RUNBOOK.md`: install, start, stop, restart, upgrade, switch modes, troubleshoot each exit code and alert, and recover from a long outage.
- `docs/DEPLOYMENT_READINESS.md`: what was verified, what was not, and the remaining steps for you.

## 4. What stays with you

- Installing the units (`sudo`), and creating a service account if you want one.
- Creating `/etc/btis/btis.env` from a template.
- Choosing test or production mode.
- Starting the services.

Production mode stays refused until `BTIS_PRODUCTION_APPROVED=yes` is in that file.

## 5. Today's temporary run

`/tmp/btis_backfill_collect.py` keeps running against `btis_test` until 17:40 UTC: block 9,551,823 at 13:05 UTC, about 1.9 seconds per block. Plan item F replaces it, and the script can then be deleted.
