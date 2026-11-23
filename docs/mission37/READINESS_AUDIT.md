# Mission 37 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0282_integration_assurance`. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No worker was started. No soak test was run. No backup was taken. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused.

The 90-second heartbeat, the 3-minute checkpoint stall, and the 10-block lag alert are existing code constants. They are not approved service objectives. A stale live sample is not a measured recovery time. Missing telemetry is not healthy.

## Inventory

| Area | Stored state | What a later reliability phase can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. One gap of 5,301 blocks after 9,544,049. Job 109 is paused at cursor 9,544,050. | The hole and the paused job. Freshness can see both. It cannot certify the chain. |
| Health | `system_health` has 142 rows. The newest `live` sample is 2026-11-22 02:17:41 America/New_York. That is older than `HEARTBEAT_STALE`, which is 90 seconds. `CHECKPOINT_STALL` is 3 minutes. `LAG_ALERT_BLOCKS` is 10. | The constants and the stale sample. Neither is an approved SLO. |
| Workers | Installed `btis*` units are 0. Live, backfill, analytics, backtest, and strategy worker processes are 0. The research server on 127.0.0.1:8766 is running. Unsigned `/btbs` returns to sign-in. | No supervised worker and no queue depth. |
| BTAS / BTSS | Features 0. 12 strategies, all `RESEARCH`. 1,536 signals, all `UNVALIDATED`. | No feature freshness and no validated signal path. |
| BTRS / BTPS / portfolio | Risk decisions 0. Paper accounts 0. Portfolio books 0. | No decision latency and no ledger to reconcile after a restart. |
| PostgreSQL | `archive_mode` off. `data_checksums` off. `track_io_timing` off. `pg_stat_statements` is absent. Recovery backups 0. | Settings that were read. No percentile, throughput, or restore measurement. |
| Operations | Operational incidents 0. Integration assurance rows 0. `health.check` does not call `incidents.record`. | An empty incident table. It is not evidence that the platform is healthy. |
| Runbooks | `docs/DEPLOYMENT_RUNBOOK.md`, `docs/btbs/RUNBOOK.md`, `docs/btss/STRATEGY_RUNBOOK.md`, and `docs/mission11/RUNBOOK.md` exist. | Text procedures. None is an approved recovery authorization for this mission. |

## Verified prior missions

The recorders exist. Their committed research rows are 0 unless the inventory says otherwise. This audit did not recompute them.

| Missions | Verified in code | Reliability meaning |
| --- | --- | --- |
| 12–16 | Freshness counts the hole. `certify_latency` stays `NOT_EVALUATED` with evidence `not measured`. | No ingestion SLO was approved. |
| 17–25 | Paper, learning, campaigns, and agents stay fail-closed. Agents grant no tool. | No worker quota and no agent job was authorized. |
| 26 | Telemetry stays `unknown` when recomputed. The SLO reading stays `NOT_EVALUATED`. The objective and the error budget stay empty. | Missing telemetry is not healthy. |
| 27 | Recovery requirements leave RPO and RTO empty. Backup stays `unverified`. The drill stays `not_run`. | A restart is not a measured recovery. |
| 28–30 | Security, performance, and release stay fail-closed. Performance objectives and percentiles stay empty. The load test stays `not_run`. Release assurance does not authorize deployment. | No capacity certificate and no release gate. |
| 31–35 | Data, execution, portfolio, monitoring, and lifecycle assurance stay `not_authorized`. | None of those certificates is a service objective. |
| 36 | `operational_validation.py` leaves operations `unknown`, recovery `NOT_EVALUATED`, and assurance `not_authorized`. Backups stay 0. Archive mode and checksums stay off. | The integration reading is not an operational acceptance. |

`app/monitoring/health.py`, `app/backtesting/disaster.py`, `performance_engineering.py`, `observability.py`, and `operational_validation.py` stay as they are. Mission 37 must not overwrite them.

## What current operations actually do

`health.evaluate` raises an alert when a live sample is older than 90 seconds, when lag exceeds 10 blocks, or when a checkpoint is older than 3 minutes. `check` writes a health sample and returns alerts. It does not insert an operational incident. This audit did not call `check`, so the 142 stored samples were not changed.

No `btis*` unit is installed under `/etc/systemd/system`, `/lib/systemd/system`, or `/usr/lib/systemd/system`. The unit files under `deployment/systemd/` are not installed. No live, backfill, analytics, backtest, or strategy worker process was running. The research API is a separate uvicorn process. It is not a supervised ingestion worker.

`performance_engineering.record_requirements` stores the three health constants and leaves latency, throughput, CPU, memory, and storage objectives NULL. `record_profile` stays `NOT_EVALUATED` while `pg_stat_statements` is absent and `track_io_timing` is off. `record_load` stays `not_run`. Those rows are not committed.

`disaster.record_requirements` leaves RPO and RTO NULL. No backup row exists. Archive mode and data checksums are off. This audit did not take a dump and did not restore one.

Paper fills use a decision id so a repeated decision does not post a second entry. There is no paper account, so that guard has not been exercised. Risk decisions are 0, so a stale authorization cannot be shown on a stored action.

## Missing reliability capabilities

1. No service owner, approved SLO, error budget, or measurement window is stored. The health constants are not that contract.
2. Ingestion is not continuously fresh. The only gap is 5,301 blocks. Job 109 is paused. The newest live sample is from 2026-11-22.
3. No worker supervisor is installed. Analytics, signals, and backtests have no running queue to measure.
4. Risk and paper continuity have no decision and no ledger event. Portfolio books are 0.
5. Capacity has no statement statistics, no I/O timing, and no percentile. No throughput was measured in this audit.
6. No soak or endurance run is stored. A clear signing scan is not one.
7. RPO and RTO are empty. Backups are 0. Archive mode and checksums are off. A process restart is not a recovery exercise.
8. Incidents are 0, and the health check does not record one. Severity labels are not approved.
9. The existing runbooks are documents. No stored approval authorizes a recovery action from them.
10. No release is deployed. `governance_versions` is absent. Production approval stays false.
11. No operational certificate, expiry, or revocation is stored.
12. `/btbs` has no operational-reliability section. The page ends at Integration.

## Root causes

1. Collection stopped at the hole. Job 109 is paused. A freshness alert cannot become an approved SLO, and this mission does not resume the job.
2. The health constants were written as alert inputs. Mission 26 and Mission 29 left the objectives empty on purpose.
3. Systemd units were never installed. No worker is available to supervise, retry, or soak.
4. Paper and risk tables were left empty. Continuity cannot be demonstrated by opening an account.
5. Statement statistics and I/O timing were left off. A capacity number would be invented.
6. Backups, archive mode, and checksums were left off. RPO and RTO were left NULL.
7. Incident recording was not hooked to `health.check`. An empty incident table is not a quiet system.
8. Missions 27, 30, and 36 already recorded recovery, release, and operations as fail-closed. This mission must not upgrade those readings into a service certificate.

## Proposed architecture

New module `app/backtesting/service_reliability.py`. It records measurements. It does not call `health.check`, `incidents.record`, `collect`, `pg_dump`, `pg_restore`, `open_account`, or `evaluate`. It does not start a worker, install a unit, enable statement statistics, or invent an SLO, an error budget, a percentile, a throughput, an RPO, or an RTO.

Chain:

`record_reliability_contract` → `record_ingestion_reliability` → `record_worker_reliability` → `record_paper_continuity` → `record_capacity_reading` → `record_endurance_reading` → `record_recovery_objectives` → `record_incident_reading` → `record_runbook_reading` → `record_release_reliability` → `record_reliability_certificate` → page → `record_reliability_stress` → `record_reliability_assurance`

Every row uses `execution_enabled` false and `result_is_performance` false. Evidence must not contain `://` or `CERTIFIED`. A blank operator raises `ConfigError`. A paper account or a `VALIDATED` strategy raises `ConfigError` containing `service`. Duplicate `rule_version` returns the stored row. New tables use `ResearchTables`. NULL stays NULL.

The spec severity words `SEV-1`, `SEV-2`, `SEV-3`, and `SEV-4` are not stored. `HEALTHY` is not stored. The health constants are stored only as observed code facts, with the service objective left empty.

| Phase | Version | State | Table | Revision |
| --- | --- | --- | --- | --- |
| 02 | `m37-contract-v1` | `uncontracted` | `btbs.reliability_contracts` | `0283_reliability_contracts` |
| 03 | `m37-ingestion-v1` | `FAIL` | `btbs.reliability_ingestion` | `0284_reliability_ingestion` |
| 04 | `m37-workers-v1` | `NOT_EVALUATED` | `btbs.reliability_workers` | `0285_reliability_workers` |
| 05 | `m37-continuity-v1` | `INSUFFICIENT_DATA` | `btbs.reliability_continuity` | `0286_reliability_continuity` |
| 06 | `m37-capacity-v1` | `NOT_EVALUATED` | `btbs.reliability_capacity` | `0287_reliability_capacity` |
| 07 | `m37-endurance-v1` | `not_run` | `btbs.reliability_endurance` | `0288_reliability_endurance` |
| 08 | `m37-recovery-v1` | `NOT_EVALUATED` | `btbs.reliability_recovery` | `0289_reliability_recovery` |
| 09 | `m37-incidents-v1` | `unknown` | `btbs.reliability_incidents` | `0290_reliability_incidents` |
| 10 | `m37-runbooks-v1` | `not_authorized` | `btbs.reliability_runbooks` | `0291_reliability_runbooks` |
| 11 | `m37-release-v1` | `not_authorized` | `btbs.reliability_releases` | `0292_reliability_releases` |
| 12 | `m37-certification-v1` | `not_authorized` | `btbs.reliability_certifications` | `0293_reliability_certs` |
| 13 | page | read-only | none | none |
| 14 | `m37-stress-v1` | `not_run` | `btbs.reliability_stress` | `0294_reliability_stress` |
| 15 | `m37-assurance-v1` | `not_authorized` | `btbs.reliability_assurance` | `0295_reliability_assurance` |

`0295_reliability_assurance` revises `0294_reliability_stress`. The certification revision is `0293_reliability_certs` because `0293_reliability_certifications` does not fit the 32-character alembic version column. Each upgrade grants writer DML, reader SELECT, and writer sequence use. Downgrade refuses when rows exist.

Phase 02 stores scope `research database`. Owner, SLO, and error budget stay empty. It stores the observed constants: heartbeat 90 seconds, stall 180 seconds, and lag alert 10 blocks. Evidence says those constants are not an approved service objective.

Phase 03 stores the measured gap, job 109 paused, and `heartbeat_stale` true because the newest `live` sample is older than 90 seconds. State stays `FAIL` while `gap_blocks` is positive. The test asserts 9,544,049 and 5,301. The job is not resumed.

Phase 04 stores installed units 0, running workers 0, and feature rows 0. State stays `NOT_EVALUATED`. No worker is started.

Phase 05 stores paper accounts 0, risk decisions 0, and portfolio books 0. State stays `INSUFFICIENT_DATA`. `open_account` and `evaluate` are not called.

Phase 06 stores `pg_stat_statements` absent, `track_io_timing` off, and percentile NULL. State stays `NOT_EVALUATED`. No statement statistics are enabled.

Phase 07 stores `soak_run` false and duration NULL. State stays `not_run`. This `not_run` is visible on the page. The later stress row is a second `not_run` and stays off the page.

Phase 08 stores RPO NULL, RTO NULL, backup rows 0, archive mode off, and data checksums off. State stays `NOT_EVALUATED`. No dump and no restore.

Phase 09 stores incident rows 0. State stays `unknown`. Evidence says missing telemetry is not healthy. `health.check` is not called.

Phase 10 stores approved runbooks 0. State stays `not_authorized`. The existing markdown files are not treated as an approval.

Phase 11 stores installed units 0 and `governance_present` false. State stays `not_authorized`. No unit is installed and `/etc/btis/btis.env` is not opened.

Phase 12 runs only after ingestion is `FAIL` and recovery is `NOT_EVALUATED`. Certified stays false. Reviewer count is 0. Expiry stays empty. Evidence says this reading does not certify operations, and it must not contain `CERTIFIED`.

Phase 13 adds a read-only Operational reliability section on `/btbs` after Integration. Empty text is `No stored operational reliability.` The reader stops before stress and assurance. The section shows `uncontracted`, `FAIL`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `not_run`, `unknown`, and `not_authorized`. It does not show `CERTIFIED`, `HEALTHY`, `SEV-1`, or `m37-assurance`. POST `/btbs` stays 405. The research server is restarted only so the new section can load.

Phase 14 calls `signing_offenders()` and stores `not_run`. No worker is killed and no outage is injected. A clear scan is not a chaos test.

Phase 15 stores `not_authorized` through `record_reliability_assurance`. Certified stays false. `authorizes_live` stays false. Scope is `research database`. Evidence says this reading does not certify operations and does not authorize live trading. The page test runs before this migration exists.

## SLI and SLO method

The contract cites the three existing alert constants and stores the owner, the SLO, and the error budget as NULL. No numeric objective is derived from the stale sample or from the hole. Ingestion stores the measured gap and the stale heartbeat as a `FAIL`, not as an error-budget burn.

## Capacity and endurance

Capacity reads whether statement statistics and I/O timing are present. Both are absent. Percentile and throughput stay NULL. Endurance stores `not_run` and does not start a soak. No worker is placed under load.

## BTRS, BTPS, and portfolio

Continuity counts decisions, paper accounts, and books. All are 0. The state is `INSUFFICIENT_DATA`. No paper action is authorized and no balance is reconstructed.

## Recovery and RTO/RPO

Recovery stores NULL for both objectives. It reads archive mode, checksums, and the backup count. It does not restore a database and does not treat the research-server restart as a recovery exercise.

## Incidents and runbooks

Incidents stay `unknown` while the table is empty and `health.check` is not called. No severity is assigned. Runbooks stay `not_authorized` with approved count 0. The markdown procedures are not executed.

## Release and rollback

Release counts installed units and the governance relation. Both are absent. No migration is applied to a production database. No unit is installed.

## Certification and observability

The certificate requires the failed ingestion reading and the unevaluated recovery reading, then stores `not_authorized`. The page does not show the stress or assurance rows. Assurance does not authorize live trading.

## Affected files

- `app/backtesting/service_reliability.py`
- `app/database/models/btbs.py`, appended after `IntegrationAssurance`
- `migrations/versions/0283_reliability_contracts.py` through `0295_reliability_assurance.py`
- `app/api/btbs_read.py` and `app/api/btbs_page.py`
- `tests/test_mission37_*.py`
- `docs/mission37/` and `docs/PROGRESS.md`
- Alembic equality pins for Missions 13–37, excluding tests that still expect `0005_btbs_schema`

Not changed: `health.py`, `disaster.py`, `performance_engineering.py`, `observability.py`, `operational_validation.py`, collectors, paper, risk, deployment units, and PostgreSQL settings.

## Acceptance criteria

- Head on `btis_test` is `0295_reliability_assurance` after the last test upgrades.
- The new reliability tables are 0 after rollback.
- Paper accounts, risk decisions, portfolio books, recovery backups, operational incidents, and `VALIDATED` strategies stay 0.
- Features stay 0. Signals stay 1,536 `UNVALIDATED`. Strategies stay 12 `RESEARCH`.
- Installed `btis*` units stay 0. No live, backfill, analytics, backtest, or strategy worker is started.
- Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049.
- Archive mode, data checksums, and `track_io_timing` stay off. `pg_stat_statements` stays absent. `governance_versions` stays absent.
- `execution_enabled` stays false on every new row. Evidence contains neither `://` nor `CERTIFIED`.
- The page section is `Operational reliability`. Empty text is `No stored operational reliability.` POST `/btbs` stays 405.
- Acceptance runs the Mission 37 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, then rolls back.
- `tests/test_mission13_page.py` and the schema tests that expect `0005_btbs_schema` stay unchanged. `tests/test_service_recovery.py` is not run.
- No `health.check`, no `incidents.record`, no `pg_dump`, no unit install, and no broadcast.

## Open questions

1. The 90-second, 180-second, and 10-block constants stay alert inputs. This mission does not approve them as SLOs.
2. The newest live sample stays the stored 2026-11-22 row unless a later approved phase writes a new sample. This mission does not call `health.check`.
3. The four markdown runbooks stay unapproved. This mission does not execute them.
4. `open_account` remains ungated. This mission does not wrap it.
5. Mission 38 is not started.
