# Deployment readiness — 2026-11-22, 03:17 UTC

Status: **cleared to install in test mode.** The six deferred tests pass, the chain in `btis_test` is intact, and no collector holds the live lock. Nothing is installed. Section 5 is the install sequence. It still needs your sudo, and it has not been run.

No sudo was used. Production database `btis` was not written.

## 1. Temporary collector

| Check | Result |
| --- | --- |
| Process | Stopped. No `btis_backfill_collect` or `app.workers.live` process at 00:04 UTC, and none at 03:17 UTC |
| How it stopped | It caught up at 14:14 UTC (block 9,555,548, head 9,555,553). The finalized subscription then dropped. That error was not classified as retryable, so the process exited instead of reconnecting |
| Fix | `SdkChainReader.finalized_headers` now turns that stream failure into `ChainUnavailable`. The live and backfill workers already reconnect on that error. Covered by `test_a_dropped_finalized_subscription_is_chain_unavailable` |
| Ports | 127.0.0.1:8766 and 127.0.0.1:8080 were free at 00:04 UTC |
| Live lock at 03:17 UTC | No advisory lock on `btis_test` |

## 2. Tests

Collector-safe suite, run at 13:56 UTC while the collector was writing:

**240 passed, 1 skipped, 1 deselected** in 10.26 s.

The skip is `tests/test_chain_live.py`: it opens a Finney socket only when `BTIS_LIVE_TESTS=1`. The deselected test is the rewind test.

The six deferred tests, run after the collector had exited. Each opens a transaction on `btis_test` and rolls it back:

**54 passed, 1 failed** in 37 min 15 s, then the failed test passed on its own.

`tests/test_auth.py::test_viewer_is_kept_out_of_admin_routes` got 503 because `btis_test` had no `analytics_%` checkpoint. The analytics pass then stored those checkpoints, and the same test passed. The other five files passed on the first run: `test_live_blocks`, `test_btas_pipeline`, `test_btbs_runner`, `test_readiness`, and the rewind test.

Schema-rebuild tests (`test_schema`, `test_btss_schema`, `test_btbs_schema`, `test_btas_contracts`, `test_backfill`) stay excluded. They drop data.

## 3. Database integrity (`btis_test` only)

| Check | Result |
| --- | --- |
| Alembic revision | `0010_runtime_upgrades`, the repository head |
| Stored span | 9,549,351 through 9,555,569, 6,219 blocks, rechecked at 03:17 UTC |
| Missing heights inside that span | 0 |
| Parent hash that disagrees with the previous block | 0 |
| Checkpoint | `live_blocks` hash matches block 9,555,569 |
| Analytics checkpoints | trades, candles, flows, whales, anomalies, market overviews, and subnet analysis, all at block 9,555,569 |
| Spec labels | 59 blocks at spec 492 (9,549,351–9,549,409), then spec 493 |
| Blocks 9,549,410–9,549,412 | Still labeled 493, the earlier decision |
| `runtime_upgrades` | 0 rows. Those blocks were stored before the table existed and were not staged again |
| `collection_jobs` | 0 rows |
| Sessions on production `btis` from an application role | 0 |

## 4. Units, test database, restart policy

`systemd-analyze verify` on copies of every unit, both timers, `btis.target`, and instance `btis-backfill@9540000-9549350` exited 0. The only warning is the host's own `snapd.service`, which is not part of BTIS.

No unit names a database. Each one sets `BTIS_ENV_FILE=/etc/btis/btis.env` and `BTIS_SERVICE=1`, and refuses the project `.env`. With that file taken from `deployment/env/btis-test.env.example`:

- `BTIS_MODE=test`;
- every URL ends in `/btis_test`;
- a database named `btis` is refused before connect (exit 78).

`deployment/env/btis-production.env.example` points at `btis` and ships with `BTIS_PRODUCTION_APPROVED=no`, so it also refuses to start. It is not the test-mode file.

`/etc/btis/btis.env` does not exist. The `btis` account does not exist. No unit is installed in `/etc/systemd/system`.

| Unit | Restart | Not restarted on |
| --- | --- | --- |
| `btis-live` | on failure, 15 s, 5 starts per 10 min | 65, 78, 79 |
| `btis-backfill@START-END` | on failure, 60 s, 5 starts per hour | 65, 78, 79 |
| `btis-research`, `btis-api` | on failure, 10 s, 5 starts per 10 min | 65, 78, 79 |
| `btis-analytics` | oneshot, timer starts it 5 min after the previous pass ends, and 2 min after boot | a pass that finds its lock held exits 0 |
| `btis-health` | oneshot, timer starts it every minute, first run 3 min after boot | an alert exits 1, which the timer shows as a failed run |
| `btis-backfill-gap` | no restart; it conflicts with `btis-live` | |

Inside the process, chain errors (including archive rate limits and a dropped finalized subscription) do not exit. The wait is 15 s, doubles up to 10 min, and returns to 15 s after a block is stored. `execution_enabled` stays false: the simulation schema rejects any other value, and no unit signs or submits.

This restart behavior is what the unit files and `tests/test_service_recovery.py` specify. It has not been observed under an installed systemd.

## 5. Test-mode install, when you approve it

Run these from `/home/nathan/Documents/Trading`. They use sudo. They have not been run.

```bash
# 1. Account
sudo useradd --system --no-create-home --shell /usr/sbin/nologin btis

# 2. Read access to the repo, and no access to the project .env
sudo setfacl -m u:btis:x /home/nathan /home/nathan/Documents
sudo setfacl -R -m u:btis:rX /home/nathan/Documents/Trading
sudo setfacl -R -d -m u:btis:rX /home/nathan/Documents/Trading
sudo setfacl -x u:btis /home/nathan/Documents/Trading/.env
sudo -u btis cat /home/nathan/Documents/Trading/.env   # must fail
sudo -u btis /home/nathan/Documents/Trading/.venv/bin/python -c "import app, sqlalchemy, bittensor; print('ok')"

# 3. Test environment only. Edit the CHANGE_ME values. Keep BTIS_MODE=test and the _test names.
sudo install -d -o root -g btis -m 0750 /etc/btis
sudo install -o btis -g btis -m 0600 deployment/env/btis-test.env.example /etc/btis/btis.env
sudoedit /etc/btis/btis.env

# 4. Schema is already at 0010_runtime_upgrades. Re-check before starting:
BTIS_DATABASE_URL="$BTIS_TEST_DATABASE_URL" .venv/bin/python -m alembic current

# 5. Confirm ports 8766 and 8080 are free, then install units.
sudo cp deployment/systemd/btis-* deployment/systemd/btis.target /etc/systemd/system/
sudo systemd-analyze verify /etc/systemd/system/btis-*.service /etc/systemd/system/btis-*.timer /etc/systemd/system/btis.target
sudo systemctl daemon-reload

# 6. The temporary collector is already stopped and holds no lock.
sudo systemctl start btis.target
sudo systemctl enable btis.target btis-live.service btis-research.service btis-api.service btis-analytics.timer btis-health.timer
journalctl -u btis-live -o cat | grep -E 'preflight ok|caught up'
```

`preflight ok` must say `mode=test` and `database=btis_test`. If it names `btis`, stop the target. Production stays off until a separate approval and `BTIS_PRODUCTION_APPROVED=yes`.

## 6. Remaining risks

- Installed behavior is unproven: the `btis` user, ACLs, `ProtectHome=read-only` over the virtualenv, timers, and the start limit.
- `runtime_upgrades` has no row for the 492→493 boundary already in `btis_test`. New blocks will record later upgrades. The hash chain itself is intact.
- Regime, correlation, and score modules reported `insufficient_history`: 247 closed 5-minute buckets are stored, and they need 289. Trades, candles, flows, whales, and anomalies completed.
- The archive still rate-limits historical reads. A dropped subscription now reconnects. A long catch-up stays slow.
- `btis-health` has nothing to page. A failure is a journal line and a failed oneshot.
- No live `SIGTERM` against the chain client has been measured. The test uses a stand-in task.
- The analytics pass holds one transaction until every module finishes. This run took about 36 minutes and was silent until the end.
