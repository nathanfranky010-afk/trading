# Deployment

Target: one Ubuntu 22.04 host, systemd user or system units, local PostgreSQL 14. Phase 14 installs the units. This document is the design they must match.

## Processes

| Unit | Command | Restart |
| --- | --- | --- |
| `btis-live.service` | `python -m app.workers.live` | `on-failure`, 5 seconds |
| `btis-backfill.service` | `python -m app.workers.backfill` | `on-failure`, 15 seconds |
| `btis-analytics.service` | `python -m app.workers.analytics` | `on-failure`, 10 seconds |
| `btis-api.service` | `uvicorn app.api.main:app --host 127.0.0.1 --port 8080` | `on-failure`, 5 seconds |

Each unit sets `EnvironmentFile=/etc/btis/btis.env` with mode `0600`, owned by the service account. The account is not a sudoer and is not a PostgreSQL superuser.

`Nice` and `CPUQuota` on backfill and analytics keep them from starving `btis-live`. Suggested starting quotas, to be measured in Phase 15: live uncapped, backfill 50%, analytics 50%. Memory limits are set after a soak test, not guessed as a hard OOM in the first install.

## Startup order

`postgresql.service`, then `btis-live`, then backfill and analytics, then the API. The API should start even when the chain is down. It reports `chain_connected=false`.

## Logging

Journald plus JSON files under `/var/log/btis/`, rotated by logrotate, retained 14 days. Log records include process, height, spec version, and job id. They omit database URLs, API keys, and ciphertext bodies. Extrinsic hashes and public SS58 addresses are included.

## Health and alerts

`btis-live` updates `system_health` at least every 30 seconds. Alert conditions, emitted as structured log events a local timer can scrape:

| Condition | Threshold |
| --- | --- |
| Chain disconnected | 60 seconds |
| Finalized lag | 10 blocks (120 seconds at 12-second blocks) |
| Checkpoint stalled while chain height advances | 3 minutes |
| Database ping failed | 2 consecutive samples |
| Disk free | under 20 GB |
| Backfill job `blocked` | immediate |
| Parser skipped a new spec | immediate |

Phase 14 ships the timer and a documented operator response. It does not send mail or chat unless you add a destination.

## Backup and recovery

- Nightly `pg_dump -Fc` of database `btis` to a local directory outside the PostgreSQL data directory, retained 7 days. `scripts/backup_btis.sh` prints `pg_dump -Fc --dbname=<name>` and does not execute it. A run on 2026-11-20 printed `pg_dump -Fc --dbname=btis_test`. Set `BTIS_BACKUP_EXECUTE=1` to run the dump. The units under `deployment/systemd/` are not enabled.
- Restore drill documented in Phase 14: create a scratch database, restore, run the reconciliation SQL that checks block parent hashes are a single chain.
- Collector recovery is the checkpoint, not the backup. A restored database resumes from `collection_checkpoints`.
- Partition detach is the retention tool. Default retention: raw events and extrinsics kept; no automatic drop in the first release. A later change needs approval because it destroys history.

## Shutdown

systemd `SIGTERM`, `TimeoutStopSec=30`. The live worker commits or rolls back the open block and closes the websocket. It does not advance the checkpoint after a rollback.

## What is not in the deployment

No public bind, no TLS terminator, no container image, and no chain node install. The host uses the public Finney and archive endpoints. Running a local node is an operator choice and only changes `BTIS` endpoint configuration.
