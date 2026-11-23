# Mission 36 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0268_research_cycle_assurance`. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No replay was run. No recovery was attempted. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused.

The later missions each store a fail-closed reading in its own tables. They do not call one another. A zero count in data, execution, portfolio, monitoring, and lifecycle certificates is not a cross-module contract. An empty paper ledger is not proof that retries are safe. Missing telemetry is not healthy.

## Inventory

| Boundary | Stored state | What a later integration phase can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. One gap of 5,301 blocks after 9,544,049. Job 109 is paused at cursor 9,544,050. Quarantined issues 2,459. `archive_mode` is off. `data_checksums` is off. | The incomplete window. It is not certified history. |
| BTAS | Trading features 0. Liquidity estimates 6: five impacts are 0 and one is NULL. | No feature version to attach to a signal. A zero impact is not a cost contract. |
| BTSS | 12 strategies, all `RESEARCH`. 1,536 signals, all `UNVALIDATED`. Every strategy `code_hash` is `0`. | Signals without a certified input and without a verifiable source. |
| BTBS | Runs 80 and 82 are completed research runs with `execution_enabled` false and `result_is_performance` false. Datasets, books, and validation folds are 0. | Two research runs. They are not an end-to-end replay. |
| BTRS / BTPS / BTES | Risk policies 0. Risk decisions 0. Paper accounts, entries, and orders 0. Execution orders 0. | No decision, no ledger event, and no unsigned order. |
| Research chain | Data, simulation, construction, adaptive, and lifecycle certifications are 0. The matching assurance tables are 0. Agent contracts 0. Approvals 0. `governance_versions` is absent. Recovery backups 0. Operational incidents 0. | Five independent fail-closed recorders. None composes the others. |

`app/paper/signal.py` posts a fill only from a stored quote after a risk decision, and a repeated decision id does not post a second entry. That guard has no stored decision to exercise. `app/execution/unsigned.py` refuses when `execution_enabled` is true. `app/risk/decision.py` returns `execution_enabled` false. `health.check` does not call `incidents.record`.

## Verified prior missions

The recorders exist. Their committed research rows are 0 unless the inventory says otherwise. This audit did not recompute them.

| Missions | Verified in code | Integration meaning |
| --- | --- | --- |
| 12–16 | Freshness counts the hole. Dataset acceptance, drift, and certification stay fail-closed. Latency stays `NOT_EVALUATED`. | A freshness check is not a lineage contract. |
| 17–23 | Paper release stays `REJECTED`. Learning does not recommend a revision. Campaigns stay `not_authorized`. | No paper account and no running experiment join the modules. |
| 24–30 | Agents stay uncontracted and grant no tool. Telemetry, recovery, security, performance, and release stay fail-closed. | No agent, backup, or release gate binds the others. |
| 31 | `historical_integrity.py` leaves the dataset uncertified. Assurance stays `not_authorized`. | Downstream modules have no certified chain input. |
| 32 | `execution_simulation.py` leaves impact `FAIL` and assurance `not_authorized`. | Backtests and paper fills have no certified execution model. |
| 33 | `portfolio_construction.py` leaves the budget `infeasible` and assurance `not_authorized`. | There is no target book to reconcile. |
| 34 | `allocation_monitoring.py` leaves degradation `INSUFFICIENT_DATA` and assurance `not_authorized`. | An empty journal is not an integration health signal. |
| 35 | `research_lifecycle.py` leaves promotion `REJECTED` and assurance `not_authorized`. It imports `signing_offenders` only. | The lifecycle does not call the data, execution, portfolio, or monitoring recorders. |

Those five modules stay as they are. Mission 36 must not overwrite them.

## What the current joins actually do

`stage_block` returns `duplicate` when the same block number and hash are already stored. It does not close the 5,301-block hole. The parent check joins only `block_number - 1`, so the hole does not fail that check.

Analytics checkpoints are behind the live cursor from earlier missions, and trading features are 0. The feature view can limit closes to `block_number <= as_of_block`, and the analytics command does not call it. Signals therefore have no stored feature lineage.

A paper fill uses the decision id as the ledger reference. The same id returns the existing entry. Risk evaluation is not stored, so this idempotency has not been exercised on a paper account. `promote` can open an account from an approved review. Approvals are 0. `open_account` itself remains ungated, and this audit did not call it.

`rewind_above` can delete chain facts above a kept hash. It was not called. There is no stored propagation from that deletion into signals, runs, paper rows, or the five research certificates, because those dependent rows are 0.

Worker restart behavior is per process. Live, backfill, and research sessions use `NullPool`. A crash does not reconstruct a certified lineage. Recovery backups are 0. Archive mode and data checksums are off.

The research page ends at Research lifecycle. Each earlier section is empty because its committed rows are 0. The sections do not share one contract version.

## Integration gaps

1. No integration contract binds a schema version, a trace id, an idempotency key, or a fingerprint across BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, and BTES.
2. Chain lineage is `FAIL` while the hole remains and the dataset certificate is absent. Features are 0, so signals have no point-in-time feature row.
3. Strategy, risk, and paper state cannot be reconciled. Signals are `UNVALIDATED`, risk decisions are 0, paper rows are 0, and execution orders are 0.
4. The virtual ledger has no event. Portfolio books are 0. There is no balance to match.
5. End-to-end replay has no certified input, no seed, and no output fingerprint. The two completed runs are not a full-system replay.
6. Paper decision ids are idempotent in code, and the ledger is empty. An empty ledger is not an idempotency proof. No concurrency test was run.
7. Recovery evidence is absent. Backups are 0. Archive mode and checksums are off. No reconstruction was validated.
8. Agents have no contract and no tool. Approvals are 0. No human approval joins a paper action to a risk decision.
9. The five certificates are absent, so a revocation has no dependent artifact to invalidate. Nothing was deleted.
10. Operational incidents are 0. `health.check` does not record one. Missing telemetry is not a healthy integration.
11. `governance_versions` is absent. Release assurance is not a stored gate for these modules.
12. `/btbs` has no integration section. The page ends at Research lifecycle.

## Root causes

1. Collection stopped at the hole. Job 109 is paused. Completeness cannot become a pass while that job stays paused, and this mission does not resume it.
2. Each mission from 31 through 35 recorded its own fail-closed chain and stopped. None was given a shared contract or a call into the previous recorder.
3. Features, risk policies, and paper accounts were left empty, so the intended BTAS to BTSS to BTRS to BTPS path has no joined rows.
4. Idempotency and unsigned execution exist as local guards. They were not exercised together on one stored workflow.
5. Backup, archive, and checksum controls were left off. A recovery reading cannot invent a restore.
6. Agents and governance were left unauthorized. There is no reviewer who can certify the join.

## Proposed architecture

New module `app/backtesting/operational_validation.py`. It records measurements. It does not call `collect`, `rewind_above`, `run_pipeline`, `feature_view`, `promote`, `open_account`, `evaluate`, `incidents.record`, `pg_dump`, or any of the five assurance recorders. It does not resume job 109, delete a row, or invent a trace id, a fingerprint, or a recovery time.

Chain:

`record_integration_contract` → `record_lineage_reading` → `record_state_consistency` → `record_ledger_reconciliation` → `record_replay_reading` → `record_idempotency_reading` → `record_recovery_reading` → `record_governance_reading` → `record_invalidation_reading` → `record_operations_reading` → `record_release_reading` → `record_operations_certificate` → page → `record_integration_stress` → `record_operations_assurance`

Every row uses `execution_enabled` false and `result_is_performance` false. Evidence must not contain `://` or `CERTIFIED`. A blank operator raises `ConfigError`. A paper account or a `VALIDATED` strategy raises `ConfigError` containing `integration`. Duplicate `rule_version` returns the stored row. New tables use `ResearchTables`. NULL stays NULL.

The spec words `TESTING`, `VERIFIED`, `CERTIFIED`, `EXPIRED`, `REVOKED`, and `RECERTIFICATION_REQUIRED` are not stored. `BLOCKED` is not stored. `FAILED` is stored as `FAIL`, matching the existing fail-closed readings. `INSUFFICIENT_DATA` and `unknown` are stored where the sample is empty or the telemetry is missing.

| Phase | Version | State | Table | Revision |
| --- | --- | --- | --- | --- |
| 02 | `m36-contract-v1` | `uncontracted` | `btbs.integration_contracts` | `0269_integration_contracts` |
| 03 | `m36-lineage-v1` | `FAIL` | `btbs.integration_lineage` | `0270_integration_lineage` |
| 04 | `m36-consistency-v1` | `NOT_EVALUATED` | `btbs.integration_consistency` | `0271_integration_consistency` |
| 05 | `m36-ledger-v1` | `INSUFFICIENT_DATA` | `btbs.integration_ledgers` | `0272_integration_ledgers` |
| 06 | `m36-replay-v1` | `FAIL` | `btbs.integration_replays` | `0273_integration_replays` |
| 07 | `m36-idempotency-v1` | `NOT_EVALUATED` | `btbs.integration_idempotency` | `0274_integration_idempotency` |
| 08 | `m36-recovery-v1` | `NOT_EVALUATED` | `btbs.integration_recovery` | `0275_integration_recovery` |
| 09 | `m36-governance-v1` | `not_authorized` | `btbs.integration_governance` | `0276_integration_governance` |
| 10 | `m36-invalidation-v1` | `not_authorized` | `btbs.integration_invalidations` | `0277_integration_invalidation` |
| 11 | `m36-operations-v1` | `unknown` | `btbs.integration_observability` | `0278_integration_operations` |
| 12 | `m36-release-v1` | `not_authorized` | `btbs.integration_releases` | `0279_integration_releases` |
| 12b | `m36-certification-v1` | `not_authorized` | `btbs.integration_certifications` | `0280_ops_certification` |
| 13 | page | read-only | none | none |
| 14 | `m36-stress-v1` | `not_run` | `btbs.integration_stress` | `0281_integration_stress` |
| 15 | `m36-assurance-v1` | `not_authorized` | `btbs.integration_assurance` | `0282_integration_assurance` |

`0282_integration_assurance` revises `0281_integration_stress`. The certification revision is `0280_ops_certification` because `0280_integration_certifications` does not fit the 32-character alembic version column. `0277_integration_invalidation` is likewise shorter than the table name. Each upgrade grants writer DML, reader SELECT, and writer sequence use. Downgrade refuses when rows exist.

Phase 02 stores scope `research database`. Contract version, trace id, and fingerprint stay empty.

Phase 03 stores the measured gap and certified false. Feature rows stay 0. State stays `FAIL` while `gap_blocks` is positive. The gap size is measured. The test asserts 9,544,049 and 5,301.

Phase 04 stores 1,536 `UNVALIDATED` signals, risk decisions 0, paper orders 0, and execution orders 0. State stays `NOT_EVALUATED`. No decision is inserted.

Phase 05 stores paper entries 0 and portfolio books 0. Reconciled balance stays NULL. State stays `INSUFFICIENT_DATA`.

Phase 06 stores the measured gap, datasets 0, and seed NULL. State stays `FAIL`. No replay is executed.

Phase 07 stores paper entries 0 and duplicate attempts 0. State stays `NOT_EVALUATED`. No concurrent worker is started. An empty ledger is not an idempotency proof.

Phase 08 stores backup rows 0, `archive_mode` off, and `data_checksums` off. Recovery seconds stay NULL. State stays `NOT_EVALUATED`. No dump and no restore.

Phase 09 stores agent contracts 0, approvals 0, and `self_certified` false. State stays `not_authorized`.

Phase 10 stores the five certification counts at 0 and rows deleted 0. State stays `not_authorized`. No historical row is rewritten.

Phase 11 stores operational incidents 0. State stays `unknown`. Evidence says missing telemetry is not healthy.

Phase 12 stores `governance_present` false. State stays `not_authorized`. No release is deployed.

Phase 12b runs only after lineage and replay are `FAIL` and the ledger is `INSUFFICIENT_DATA`. Certified stays false. Reviewer count is 0. Expiry stays empty. Evidence says this reading does not certify operations, and it must not contain `CERTIFIED`.

Phase 13 adds a read-only Integration section on `/btbs` after Research lifecycle. Empty text is `No stored integration.` The reader stops before stress and assurance. The section shows `uncontracted`, `FAIL`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `unknown`, and `not_authorized`. It does not show `CERTIFIED`, `VERIFIED`, `TESTING`, `HEALTHY`, `not_run`, or `m36-assurance`. POST `/btbs` stays 405. The research server is restarted only so the new section can load.

Phase 14 calls `signing_offenders()` and stores `not_run`. No row is deleted and no duplicate command is sent. A clear scan is not an integration stress test.

Phase 15 stores `not_authorized` through `record_operations_assurance`. Certified stays false. `authorizes_live` stays false. Scope is `research database`. Evidence says this reading does not certify operations and does not authorize live trading. The page test runs before this migration exists.

## Contracts and lineage

The contract stores no shared schema version. Lineage counts the hole, the feature table, and certified data rows. It does not walk a block into a feature or a signal. A signal is not back-filled with a fingerprint.

## Risk, ledger, and portfolio

Consistency counts signals, risk decisions, paper orders, and execution orders. The ledger counts paper entries and portfolio books and leaves the reconciled balance NULL. No fee is allocated and no exposure is invented.

## Replay and idempotency

Replay stays `FAIL` while the hole remains and datasets are 0. Idempotency counts entries and does not submit a repeated command. The existing decision-id guard is not treated as a completed concurrency test.

## Recovery

Recovery reads `archive_mode`, `data_checksums`, and the backup-row count. It does not call `pg_dump` or `pg_restore`. Recovery time stays NULL.

## Agents and governance

Governance counts agent contracts and approvals. Both are 0. `self_certified` stays false. No tool is granted and no strategy is activated.

## Invalidation and observability

Invalidation counts the five certificate tables and deletes nothing. Operations counts incidents and stores `unknown`. A missing incident is not a healthy system.

## Security and release

The release reading records that `governance_versions` is absent and does not deploy. `execution_enabled` stays false. No environment file is opened and no secret is copied into evidence.

## Independent certification

The operations certificate requires lineage `FAIL`, replay `FAIL`, and ledger `INSUFFICIENT_DATA`, then stores `not_authorized`. Reviewer count stays 0. Stress is `not_run`. Assurance does not authorize live trading.

## Affected files

- `app/backtesting/operational_validation.py`
- `app/database/models/btbs.py`, appended after `ResearchCycleAssurance`
- `migrations/versions/0269_integration_contracts.py` through `0282_integration_assurance.py`
- `app/api/btbs_read.py` and `app/api/btbs_page.py`
- `tests/test_mission36_*.py`
- `docs/mission36/` and `docs/PROGRESS.md`
- Alembic equality pins for Missions 13–36, excluding tests that still expect `0005_btbs_schema`

Not changed: the five research recorders, collectors, paper, risk, execution, `app/monitoring/`, and deployment units.

## Acceptance criteria

- Head on `btis_test` is `0282_integration_assurance` after the last test upgrades.
- The new integration tables are 0 after rollback.
- Paper accounts, risk decisions, execution orders, agent contracts, approvals, and `VALIDATED` strategies stay 0.
- Signals stay 1,536 `UNVALIDATED`. Strategies stay 12 `RESEARCH`. Features stay 0.
- Liquidity estimates stay 6. Their impacts stay five zeros and one NULL.
- Quarantined issues stay 2,459. Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049.
- Recovery backups stay 0. `archive_mode` stays off. `data_checksums` stays off. `governance_versions` stays absent. Operational incidents stay 0.
- `execution_enabled` stays false on every new row. Evidence contains neither `://` nor `CERTIFIED`.
- The page section is `Integration`. Empty text is `No stored integration.` POST `/btbs` stays 405.
- Acceptance runs the Mission 36 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, then rolls back.
- `tests/test_mission13_page.py` and the schema tests that expect `0005_btbs_schema` stay unchanged. `tests/test_service_recovery.py` is not run.
- No `collect`, no `rewind_above`, no `promote`, no `open_account`, no `incidents.record`, and no broadcast.

## Open questions

1. The paper decision-id guard is real and unexercised. This mission does not open an account to demonstrate it.
2. `open_account` remains ungated. This mission does not wrap it.
3. The five assurance modules stay independent. This mission counts their certificates and does not recompute them.
4. Archive mode and checksums stay off. No restore objective is invented.
5. Mission 37 is not started.
