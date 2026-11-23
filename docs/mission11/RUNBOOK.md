# Mission 11 runbook

These steps match the commands in the repository on 2026-11-22. `execution_enabled` stays false. Nothing here signs or broadcasts. Installing or starting a systemd unit remains the procedure in `docs/DEPLOYMENT_RUNBOOK.md` and is not approved by this mission.

The research pages use `BTIS_RESEARCH_DATABASE_URL`, then `BTIS_TEST_DATABASE_URL`. Worker commands that call `load_config` use `BTIS_DATABASE_URL`. A manual run without `BTIS_MODE` is held to test mode and refuses a database whose name does not end in `_test`. The paper command uses the research URL and also refuses any other name.

## Startup

The research server that is running was started by hand:

```bash
.venv/bin/python -m uvicorn app.api.research:app --host 127.0.0.1 --port 8766
```

It serves `btis_test` with sign-in on. An unsigned visit to `/readiness` returns to the sign-in page. Readiness, freshness, and incidents on that page are computed from stored rows. Opening the page does not start a worker and does not insert an incident.

`btis_test` is at revision `0019_operational_incidents`. Confirm it with the migrate role against the test database before any later worker run:

```bash
BTIS_DATABASE_URL="$BTIS_TEST_DATABASE_URL" .venv/bin/python -m alembic current
```

## Shutdown

Stop the research server with SIGTERM. The process exits and leaves the database unchanged. A collector stopped with SIGTERM finishes or rolls back the open block, keeps the last committed checkpoint, and exits 0. The units are not installed, so there is no `systemctl stop` to run.

## Restart

Restart the research server by stopping it and starting the same uvicorn command. That reloads page code. It does not move a checkpoint.

A paper worker restart is `python -m app.workers.paper --run --account <id>`. It refuses a database name that does not end in `_test`. It processes stored signals from its cursor. It does not sign. Do not point it at the 1,536 stored signals unless that pass is approved: they are `UNVALIDATED` and each would be recorded as a refusal.

The live collector, analytics timer, and health timer stay stopped until a later approval. Their start commands are in `docs/DEPLOYMENT_RUNBOOK.md`.

## Database

A failed database probe is temporary. The second consecutive failure is the alert. The next successful probe clears the failure count. The health command writes that sample only when the probe succeeds. It reads `BTIS_DATABASE_URL`, so leave that command on the test database.

Migrate `btis_test` only, as the migrate role, and only to the repository head. Production stays at its current schema. Do not drop a database to clear a failed sample.

## Runtime upgrade

A spec outside {491, 492, 493} is blocked. The collector records the rejection and does not store the block. The paper path posts no buy. The dry-run path stores a rejection and does not complete. Add a spec only after its fixtures and profile exist. Do not relabel a stored block with a guessed spec.

## Checkpoints

Catch-up resumes from the last committed block. A repeated backfill does not insert the same block twice. An analytics pass does not move `live_blocks` backward, and a lower ingestion watermark does not pull the analytics checkpoint backward. Do not edit checkpoint rows by hand. The stored gap stays 2,904 blocks until a later approved pass advances the analytics checkpoints.

## Incidents

`/readiness` lists the current causes, including `checkpoint_stalled`, with severity, evidence, and an action. The action is to read the stored row. Collection was not restarted. `app.monitoring.incidents` can acknowledge, resolve, and suppress a cause. A repeated name and evidence updates the open row. There is no incident command-line tool. The page itself does not insert a row.

## Halt

Paper halt is `python -m app.workers.paper --stop --account <id>`. The worker records a stop alert and refuses further signals. `--resume` after a stop raises `stopped`. Pause is separate and can be resumed.

Dry-run halt is the in-memory machine halt persisted by `app.execution.store`. A halted machine processes nothing further. Resume does not clear it. There is no dry-run worker command. Leave a halted checkpoint halted.

## Paper reconciliation

Balances are the replay of `paper_entries` through the ledger. `snapshot` rebuilds cash, alpha, realized TAO, and equity. A journal that does not match its legs raises `ConfigError` before the new entry commits. The Phase 06 fixture approved one synthetic fill, replayed it to the same cash and equity, refused the stored buy, and rolled back. No paper account remains. The paper page states that the account is not a blockchain transaction.

## Monitoring upkeep

The live thresholds in `app/monitoring/health.py` stay 90 seconds, 3 minutes, and 10 blocks. The regime, correlation, and score passes still require 289 closed 5-minute buckets. Do not change those numbers to clear a blocked row. CPU is empty on the stored samples, and one strategies sample stores 83,267,584 bytes of RSS. No service objective is set beyond those existing thresholds.
