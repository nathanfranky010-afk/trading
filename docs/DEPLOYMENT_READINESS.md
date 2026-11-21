# Deployment readiness — 2026-11-21

Status: **ready to install in test mode.** Nothing is installed, enabled or started. Production stays refused until you approve it and set `BTIS_PRODUCTION_APPROVED=yes` in `/etc/btis/btis.env`.

## Verified in the repository

| Item | How |
| --- | --- |
| Unit syntax and references | `systemd-analyze verify` on copies of every unit, timer and the target, plus one backfill instance (systemd 249). No BTIS warnings. Also a test. |
| Each failure class maps to its exit code, and 65, 78 and 79 are not restarted | `tests/test_service_recovery.py`, unit text checks |
| A service without its environment file, or with the project `.env`, or a group-readable file, exits 78 | tests, and a run of `BTIS_SERVICE=1 python -m app.workers.live --collect` (exit 78) |
| Test mode refuses a database not named `_test`; production needs approval and refuses `_test` names | tests, and a manual analytics run against a database named `btis` (exit 78, no connection made) |
| An unreachable database exits 75; a schema behind head exits 78 | tests on `btis_test` |
| A second holder of a role lock is refused; a skipped analytics pass exits 0 without running | tests on `btis_test` |
| Catch-up fills a gap larger than 30 in batches and resumes from the last committed block after a stop | tests with a fake store |
| Chain errors retry with doubling delays from 15 s to 10 minutes, starting over after progress; endpoint rate-limit refusals count as chain errors | tests, and the `btis_test` collector since 13:44 UTC: refusals log a reconnect and collection continues at about 0.7 s per block |
| A range backfill pauses on a chain error, resumes from its cursor, completes, and a rerun stores nothing twice | test on `btis_test` with the captured 491→492 boundary blocks, rolled back |
| A range blocks on an unsupported runtime and on a conflicting stored hash, and may not reach the live stream | tests on `btis_test`, rolled back |
| `SIGTERM` stops a worker with exit 0 within 5 seconds | subprocess test |
| The web apps refuse to start as services without the environment file | subprocess tests |
| Health alerts come from stored state | test on `btis_test`, rolled back; a manual run on `btis_test` raised `live_heartbeat_missing` and exited 1 |
| Concurrent partition checks no longer race on `GRANT` | four repeated runs while the collector wrote `btis_test` |
| Existing behavior | collector-safe suite: 240 passed, 1 skipped |

## Not verified

- **Installed units under systemd.** Running as `btis`, the ACLs, `ProtectHome=read-only` with the `.venv`, timers firing, and `Restart` and start-limit behavior all need the install. Runbook section 1 has a check for the account's imports.
- **A live `SIGTERM` against the real chain.** The shutdown test uses a stand-in task. The block transaction boundary is the same code the collector has used since Phase 06.
- **Catch-up and range backfill against the archive endpoint.** These were tested with the captured fixtures and fakes. The `/tmp` collector exercises the same `assemble` and `ingest` path against Finney.
- **The collector-conflicting tests** (`test_live_blocks`, the rewind test, `test_btas_pipeline`, `test_btbs_runner`, `test_readiness`, `test_auth`). These wait until the `/tmp` collector stops.
- **Alert delivery.** Alerts are journal lines and a failed `btis-health` unit; there is no mail or chat.

## Known conditions

- The archive endpoint has refused historical reads since 13:10 UTC ("Historical work rate limit exceeded", budget `historical_references`) about every 2 to 3 minutes. Progress continues between refusals. The services treat this as a chain error and wait, so long catch-ups slow down rather than stop.
- The temporary `/tmp/btis_backfill_collect.py` was restarted at 13:44 UTC on the repository code (`serve`, `serve_with_retry`, the live lock) and runs on `btis_test` until 17:40 UTC. It writes the live heartbeat.

## Remaining steps for you

1. Approve installing in test mode. Then follow `DEPLOYMENT_RUNBOOK.md` section 1: account, ACLs, `/etc/btis/btis.env` from the test template, and copying the units.
2. Stop the `/tmp` collector before starting `btis-live`. Both take the same heights, and only `btis-live` holds the live lock.
3. Start `btis.target`, and check `preflight ok`, `caught up`, and a clean `btis-health` within a few minutes.
4. After a test-mode soak, decide on production: migrate `btis`, switch the environment file (runbook section 9), and restart.
