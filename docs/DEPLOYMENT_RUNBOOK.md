# Deployment runbook

Operator procedures for the units in `deployment/systemd/`. The design is in `DEPLOYMENT.md`. The `sudo` steps are yours. Start in test mode against `btis_test`, and switch to production only after approval.

Paths below assume the repository at `/home/nathan/Documents/Trading`.

## 1. One-time setup

1. Create the service account. It has no login shell, no sudo, and no home directory:

   ```bash
   sudo useradd --system --no-create-home --shell /usr/sbin/nologin btis
   ```

2. Give it read access to the repository and the virtual environment. The units mount `/home` read-only, so this is the only access needed:

   ```bash
   sudo setfacl -m u:btis:x /home/nathan /home/nathan/Documents
   sudo setfacl -R -m u:btis:rX /home/nathan/Documents/Trading
   sudo setfacl -R -d -m u:btis:rX /home/nathan/Documents/Trading
   sudo -u btis /home/nathan/Documents/Trading/.venv/bin/python -c "import app, sqlalchemy, bittensor; print('ok')"
   ```

   The project `.env` must stay unreadable to `btis`: `sudo setfacl -x u:btis /home/nathan/Documents/Trading/.env` and check with `sudo -u btis cat /home/nathan/Documents/Trading/.env`, which must fail.

3. Create the environment file from the test template, then edit the `CHANGE_ME` values:

   ```bash
   sudo install -d -o root -g btis -m 0750 /etc/btis
   sudo install -o btis -g btis -m 0600 deployment/env/btis-test.env.example /etc/btis/btis.env
   sudoedit /etc/btis/btis.env
   ```

   Every database name must end in `_test`. The workers use the writer role, the API the reader role.

4. Check that `btis_test` is at the repository head. As your own user, with the migrate role's URL for `btis_test`:

   ```bash
   BTIS_DATABASE_URL="$BTIS_TEST_DATABASE_URL" .venv/bin/python -m alembic current
   BTIS_DATABASE_URL="$BTIS_TEST_DATABASE_URL" .venv/bin/python -m alembic upgrade head
   ```

   A service whose database is behind head exits 78 and names both revisions.

5. Install the units:

   ```bash
   sudo cp deployment/systemd/btis-* deployment/systemd/btis.target /etc/systemd/system/
   sudo systemd-analyze verify /etc/systemd/system/btis-live.service
   sudo systemctl daemon-reload
   ```

## 2. Start, stop, status

Start only after `docs/DEPLOYMENT_READINESS.md` says the six deferred tests passed, and only with approval. Before `systemctl start`:

- the temporary collector (`/tmp/btis_backfill_collect.py`) must be stopped, because it holds the `live_blocks` lock;
- nothing may be listening on 127.0.0.1:8766 or 127.0.0.1:8080;
- `/etc/btis/btis.env` must be the test file (`BTIS_MODE=test`, database names ending in `_test`).

The exact command list is in section 5 of `docs/DEPLOYMENT_READINESS.md`.

| Action | Command |
| --- | --- |
| Start everything | `sudo systemctl start btis.target` |
| Start at boot | `sudo systemctl enable btis.target btis-live.service btis-research.service btis-api.service btis-analytics.timer btis-health.timer` |
| Stop everything | `sudo systemctl stop btis.target btis-analytics.timer btis-health.timer` |
| Stop the collector only | `sudo systemctl stop btis-live` |
| Status | `systemctl list-units 'btis*'` and `systemctl list-timers 'btis*'` |
| Logs | `journalctl -u btis-live -f -o cat` (JSON lines) |
| Alerts | `journalctl -u btis-health --since -1h -o cat \| grep '"alert"'` |
| Run a pass now | `sudo systemctl start btis-analytics.service` |
| Backfill jobs | `sudo -u btis env BTIS_ENV_FILE=/etc/btis/btis.env BTIS_SERVICE=1 PYTHONPATH=$PWD .venv/bin/python -m app.workers.backfill status` |

A stop sends `SIGTERM`. The collector finishes or rolls back the open block, keeps its checkpoint on the last committed block, and exits 0 within 30 seconds.

## 3. Startup order and first start

`btis-live` first catches up from its checkpoint to the finalized head, then subscribes. On 2026-11-21 that catch-up ran at about 0.8 seconds per block, slower when the archive rate limit refused a read. Heartbeats continue during catch-up, so `lag` alerts show progress and `live_heartbeat_stale` does not fire.

Check the first start:

```bash
journalctl -u btis-live -o cat | grep -E 'preflight ok|caught up'
```

`preflight ok` names the mode, the database, and the revision.

## 4. Troubleshooting by exit code

Find the code with `systemctl status btis-live` ("status=78") or the last `"exit_code"` JSON line.

| Code | What happened | What to do |
| --- | --- | --- |
| 78 | Configuration refused: environment file missing, wrong mode, bad permissions, missing variable, schema behind head | Read the message. Fix `/etc/btis/btis.env` or migrate, then `sudo systemctl reset-failed btis-live && sudo systemctl start btis-live`. |
| 79 | Runtime unsupported: the chain moved to a spec with no parser suite | Do not edit the registry by hand. Capture the new spec's fixtures, add and test its profile in `app/blockchain/runtimes.py`, deploy, then `reset-failed` and start. Stored data stays valid up to the rejected block. |
| 65 | Data conflict: a stored block has another hash, or a parent does not match | Inspect the job's `last_error` and the stored neighbors. A reorg below finality should not happen; treat it as an incident. The job stays `blocked` until you resolve it. |
| 75 | Temporary: database unreachable, or another collector holds the live lock | Check `systemctl status postgresql` and `ps -ef \| grep app.workers`. systemd restarts it; after 5 starts in 10 minutes it stops trying, and you need `reset-failed`. |
| 1 | Unclassified failure | Read the `error_class` line and the journal around it. |
| 0 | Stopped or completed | Nothing. |

Chain errors such as rate limits and closed sockets do not appear here. The worker logs `chain unavailable; reconnecting in N s` and retries with delays from 15 seconds up to 10 minutes.

## 5. Alerts

| Alert | Likely cause | Response |
| --- | --- | --- |
| `live_heartbeat_missing`, `live_heartbeat_stale` | `btis-live` is stopped, failed, or hung | `systemctl status btis-live`, then read its exit code. |
| `chain_disconnected` | Endpoint down or refusing | Wait for the reconnect lines. Persistent refusals: check the endpoint and the archive budget. |
| `lag` | Catch-up after an outage, or a slow archive | Normal while it falls. If it grows, check the reconnect lines. |
| `checkpoint_stalled` | Collector hung or reconnecting | If the heartbeat is fresh, it is retrying the chain. Otherwise restart `btis-live`. |
| `database_down` | PostgreSQL stopped or unreachable | `systemctl status postgresql`. The workers exit 75 and restart. |
| `disk_low` | Under 20 GB on `/var/lib/postgresql` | Free space or extend the volume before PostgreSQL stops accepting writes. |
| `job_blocked` | A job hit 65 or 79 | `backfill status`, then the matching row in section 4. |
| `runtime_unsupported` | The collector rejected a new spec | Section 4, code 79. |

## 6. Historical backfill

Ranges must end at or below the live checkpoint. Start one instance per range:

```bash
sudo systemctl start btis-backfill@9540000-9549350.service
journalctl -u btis-backfill@9540000-9549350 -f -o cat
```

Stopping it keeps the cursor. Starting the same instance again resumes from the cursor, and a completed range exits 0 at once. A range overlapping stored blocks stores nothing twice.

To fill the live gap without subscribing (for example, before a planned restart), run `sudo systemctl start btis-backfill-gap.service`. It stops `btis-live` while it runs; start `btis-live` again afterwards.

## 7. Recover from a long outage

1. `sudo systemctl start btis.target`. The collector resumes from its checkpoint.
2. Watch `lag` fall in `journalctl -u btis-health`. At about 1.5 seconds per block, a day of blocks (7,200) takes about 3 hours.
3. If the archive refuses historical reads, the collector waits and retries. Leave it running.

## 8. Upgrade the code

1. `sudo systemctl stop btis.target btis-analytics.timer btis-health.timer`.
2. Update the repository, then migrate `btis_test` (or production after approval) as your own user.
3. `sudo systemctl daemon-reload` if unit files changed, after copying them again.
4. `sudo systemctl start btis.target`. A schema behind head exits 78 instead of writing.

## 9. Switch to production (after approval only)

1. Stop everything (section 2).
2. Copy `deployment/env/btis-production.env.example` over `/etc/btis/btis.env` with the same owner and mode, fill it, and set `BTIS_PRODUCTION_APPROVED=yes`.
3. Migrate the production database to head.
4. Start `btis.target`. `preflight ok` must name `production` and the production database.

Without `BTIS_PRODUCTION_APPROVED=yes`, every service exits 78.

## 10. Remove

```bash
sudo systemctl disable --now btis.target btis-live btis-research btis-api btis-analytics.timer btis-health.timer
sudo rm /etc/systemd/system/btis-* /etc/systemd/system/btis.target
sudo systemctl daemon-reload
```

The environment file, the databases and the account are left in place.
