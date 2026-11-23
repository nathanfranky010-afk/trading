# Mission 11 Phase 01 audit

Read on 2026-11-22. No implementation file was changed. `execution_enabled` stays false. Nothing was signed or broadcast. The only matching process is the research server, `uvicorn app.api.research:app` on `127.0.0.1:8766`. `systemctl list-unit-files 'btis*'` listed 0 unit files. The units under `deployment/systemd/` are files in the repository and are not installed.

Mission 10 left every system blocked on `/readiness`. That page is a stored-evidence view. It is not the Mission 11 status model, and it is not a heartbeat.

## What is monitored now

| Capability | Where it lives | What it covers |
| --- | --- | --- |
| Live heartbeat | `Heartbeat` in `app/collectors/blocks/service.py` | One `system_health` row for process `live`, at most every 30 seconds, with finalized height, committed height, lag, chain connection, and the exception class. |
| Health check | `app/monitoring/health.py` | Reads stored state. Alerts are log lines. One `health` sample stores the alert names in `last_error`. |
| Analytics sample | `app/analytics/pipeline.py` | One `btas:<stream>` row after a pass, including `insufficient_history`. |
| Strategy sample | `app/strategy/publish.py` | One `strategies` row with lag and RSS when that pass runs. |
| Readiness page | `app/api/readiness.py` | Stored checkpoints, spec, freshness against the last finalized sample, and empty paper, risk, and dry-run tables. |
| Paper and dry-run alerts | `paper_alerts`, `execution_alerts` | Rows written when those workers or the dry-run machine record an event. Both tables are empty. |
| Database probe | `probe_database` | `SELECT 1` with a 5-second connect timeout. The stored error is the exception class. |

The health check’s existing thresholds are code, not a new service objective: a live heartbeat older than 90 seconds, a live checkpoint unchanged for 3 minutes, lag above 10 blocks, a second consecutive database failure, and free disk under 20 GiB. The checker does not open the chain.

## Operational status

The status words are the Mission 11 model. They come from stored rows and the process list, not from the existence of source files.

| System | Status | Evidence |
| --- | --- | --- |
| BTIS | BLOCKED | No collector process. The last `live` sample is 2026-11-22 02:17:41 America/New_York: finalized 9,560,645, committed 9,558,426, lag 2,219, chain connected, database ok. `live_blocks` was written at 02:18:00 as block 9,558,473. The stored head is 2,172 blocks behind that sample’s finalized height. |
| BTAS | BLOCKED | Eight analytics checkpoints remain 9,555,569, 2,904 blocks behind the stored head. Regimes, correlations, and scores have no checkpoint. Their samples still say 289 closed 5-minute buckets are required and 247 are stored. |
| BTSS | BLOCKED | Watermark 9,555,569. 1,536 signals, all `UNVALIDATED`, none with an expiry, none with execution enabled. One `strategies` sample exists, at 02:06:00, lag 2,256. |
| BTBS | UNKNOWN | Runs 80 and 82 completed with execution disabled. No backtest process is running, and no backtest heartbeat is stored, so a current job has no health evidence. |
| BTRS | BLOCKED | No stored decision. A stored buy stops on a null expiry. No risk heartbeat is stored. |
| BTPS | UNKNOWN | No paper account, no paper process, and no paper heartbeat. The journal can reconcile a fixture inside a rolled-back transaction. That is not a running account. |
| BTES | BLOCKED for live execution. UNKNOWN for a dry-run order. | Live execution is not implemented. No dry-run order and no dry-run process are stored. |

The one `health` sample, at 2026-11-21 08:27:39, records `live_heartbeat_missing`. No later health-check sample is stored. CPU is empty on 141 of 142 `system_health` rows.

## Missing capabilities

- No status row uses HEALTHY, DEGRADED, BLOCKED, FAILED, or UNKNOWN. `/readiness` says READY or blocked for a check.
- Analytics, strategy, backtest, paper, and dry-run have no heartbeat rule and no stall rule. The 90-second and 3-minute rules apply to the live collector only.
- Alerts have no severity, first-observed time, acknowledgement, resolution, or suppression. They are not a table. Paper and dry-run alert tables do not feed the health check.
- No monitor compares paper legs with the replayed ledger while a worker runs. `snapshot` reconciles when an entry is posted.
- No monitor stores risk-policy violations, emergency-halt activation, or an unexpected `execution_enabled` change as an incident. The database constraints already reject `execution_enabled = true`.
- PostgreSQL monitoring is the ping, the advisory locks used by live, analytics, and strategies, and the paper row lock. There is no connection-pool or lock-wait series. Paper does not take the advisory lock.
- `btis-health.timer` and `btis-analytics.timer` are not installed. The analytics unit, when installed, runs `app.workers.analytics` and then `app.workers.strategies`. Paper, backtest, and dry-run have no unit.
- `app.monitoring.health` reads `BTIS_DATABASE_URL` through `load_config`. The research pages read the research URL. A health check pointed at the worker URL would see the production role’s smaller `btis` view.

## Root causes

- The collector and the timers are stopped, so heartbeats and checkpoints stop advancing. The stored lag is the result.
- Signal publish leaves expiry null, and the registry cannot assign `VALIDATED`. Risk, paper, and dry-run then have nothing current to record.
- Regime, correlation, and score passes stop on the 289-bucket requirement. They write a health error and no checkpoint.
- The health checker was built for the live collector. The later systems added their own samples or alert rows and were not added to `evaluate`.
- Alert delivery is a log line because no incident table was part of that checker.

## Proposed architecture

Stay on `btis_test`. Do not install systemd, start the collector, migrate production, or set `execution_enabled` true. Do not add a freshness number that has not been measured. The live thresholds already in `app/monitoring/health.py` stay the live-collector rules.

Health state is computed from stored samples and checkpoints:

- HEALTHY only when the required sample exists, its age is inside the existing live thresholds, and the checkpoint matches the comparison that `/readiness` already uses.
- DEGRADED when processing samples continue and a measured lag exceeds the live checker’s 10-block rule. Analytics stays BLOCKED while it is 2,904 blocks behind; that gap is not relabeled by a new target.
- BLOCKED when the required checkpoint, worker sample, or safety input is absent.
- FAILED when a stored sample or job row records a processing failure.
- UNKNOWN when the subsystem has no sample and no checkpoint to judge.

Phase 05 can add one `btis` incident table on `btis_test`: severity, evidence, first observed time, current state, recommended action, and acknowledgement. Deduplicate on alert name plus evidence. The health checker keeps reading stored rows and keeps refusing a chain connection. It should read the research URL for this mission, so it does not open the production role’s view.

Paper validation replays the existing ledger and the rolled-back fixture. It does not invent a trade. Recovery tests reuse the existing retry, rollback, halt, and duplicate-log checks. They do not restart a production service.

## Affected files

A later approved phase would read `app/monitoring/health.py`, `app/collectors/blocks/service.py`, `app/analytics/pipeline.py`, `app/strategy/publish.py`, `app/workers/`, `app/paper/account.py`, `app/execution/lifecycle.py`, and `app/api/readiness.py`. An incident table would be a new migration after `0017_btes_schema`, applied to `btis_test` only. The dashboard change belongs on `/readiness`, not a second application. Runbooks belong beside `docs/DEPLOYMENT_RUNBOOK.md`.

## Monitoring formulas

| Rule | Existing value | Scope |
| --- | --- | --- |
| Live heartbeat interval | 30 seconds | `live` sample |
| Heartbeat stale | 90 seconds | health check |
| Checkpoint stall | 3 minutes since `live_blocks.updated_at` | health check |
| Lag alert | finalized height minus committed height, alert above 10 blocks | `live` sample |
| Database alert | second consecutive failed `SELECT 1` | health probe |
| Disk floor | 20 GiB | health check |
| Analytics and strategy gap | stored head minus checkpoint block | readiness page, measured at 2,904 blocks |
| Stored-head gap | last finalized sample minus `live_blocks`, measured at 2,172 blocks | readiness page |
| Paper reconciliation | replayed legs match stored legs | on each paper post |
| Fee | `gross_input_rao * fee_rate // 65535` when both inputs are stored | unchanged |

No service objective is set. A missing sample stays UNKNOWN or BLOCKED. It does not become a zero lag.

## Failure recovery

The mechanisms already in the repository stay the recovery path: live retry with doubling delay, backfill resume from the cursor, advisory lock for analytics and strategies, nested-transaction rollback for a crashed dry-run write, duplicate sequence refusal, and sticky halt. Phase 04 tests those paths where a test is missing. It does not enable a timer and does not restart the collector.

## Security and operational risks

- The health command’s default URL is the worker URL. Using it without the research URL can read or write the production role’s database. This mission keeps the checker on `btis_test`.
- A stopped collector looks quiet. The last successful samples still say the chain was connected. Age, not the old `chain_connected` flag, is the evidence that the process has stopped.
- Empty paper and dry-run tables are fail-closed results. A monitor that treats empty as HEALTHY would hide the missing worker.
- Signing and broadcasting remain unreachable from the research, paper, risk, and dry-run packages. SCALE bytes stay empty.

## Acceptance criteria

1. Each of the seven systems has one status from the Mission 11 model, computed from stored evidence.
2. A missing live sample older than 90 seconds, or a live checkpoint unchanged for 3 minutes, is visible without starting the collector to clear it.
3. Analytics and strategy lag stay the measured block gap until a new stored checkpoint replaces it.
4. Specs outside {491, 492, 493} remain a blocked or failed check.
5. An incident row, if added, carries severity, evidence, first observed time, state, and an operator action, and a repeated cause does not insert a second open row.
6. Paper reconciliation passes on a rolled-back fixture, and a stored buy is still refused.
7. Recovery tests leave `execution_enabled` false and do not restart a service.
8. `/readiness` shows the operational status next to the stored checkpoint. HEALTHY requires the checks that define it. UNKNOWN stays when the sample is absent.
9. The research URL is the database for any new research-side monitor. Production is not migrated.

## Recommended order

- Phase 02. Compute the five statuses from samples and checkpoints already stored. Persist a source timestamp. Do not start a worker to create a sample.
- Phase 03. Freshness and lineage checks using the comparisons already on `/readiness` and in `docs/mission10/LINEAGE.md`.
- Phase 04. Recovery tests for gaps not already in `tests/test_service_recovery.py` and `tests/test_mission10_recovery.py`. No service restart.
- Phase 05. Incident rows on `btis_test`, fed by the existing alert names plus paper, risk, and halt evidence.
- Phase 06. Paper validation through the ledger and a rolled-back fixture.
- Phase 07. Record measurements. Set no objective beyond the thresholds already in code.
- Phase 08. Extend `/readiness` with the operational status. Do not show HEALTHY without the stored checks.
- Phase 09. Runbooks for startup, shutdown, restart, halt, and reconciliation. Installing a unit remains a separate approval.

The schema tests that still expect revision `0005_btbs_schema` stay unrun. Rewriting them is test safety and is not this phase.
