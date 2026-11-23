# Mission 27 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0152_telemetry_resilience`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No backup was taken. No database was restored. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

There is no verified backup manifest, no WAL archive, and no disaster-recovery module. A missing backup is unverified. An empty ledger is not a reconciled ledger. A recovery recommendation is not a restore.

## Inventory

| System | Stored state | What recovery can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,787, 493 = 9,064. No upgrade row reaches spec 493. Blocks 9,549,410–9,549,412 labeled 493: 3. Job 109 is the only collection job and is `paused` at cursor 9,544,050. Checkpoint `backfill_109` is 9,544,049. One gap of 5,301 blocks after 9,544,049. No stored block has spec 494. No parent hash is null. Operational incidents are 0. `wal_level` is `replica`. `archive_mode` is `off`. `archive_command` is disabled. `data_checksums` is `off`. `pg_stat_archiver` has archived 0 files. | The stored blocks and the measured gap. The 5,301 missing blocks are not in this database. Live ingest can rewind a parent mismatch by deleting later chain facts. That rewind was not run. |
| BTAS | There is no `btas` schema. Analytics tables live in `btis`. Candle checkpoint `analytics_candles` is 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. The same last block is stored for anomalies, flows, liquidity, market overviews, subnet analysis, trades, and whales. Regime rows 0. Correlation rows 0. Liquidity estimates 6: 1 null `price_impact`, 5 zeros. | Checkpoints. A zero price impact stays a stored zero. It is not a reconstructed quote. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve strategy versions, and every `code_hash` is `0`. Twelve distinct `config_hash` values are stored. 1,536 signals, all `UNVALIDATED`. The signal unique key is version, lifecycle, block, and input version. | Unvalidated signals and placeholder code hashes. A hash of `0` is not a replayable digest. |
| BTBS | 148 tables. Campaigns, datasets, certification results, paper releases, agent contracts, quality-governance rows, and all twelve telemetry tables are 0. Runs 80 and 82 remain completed `buy_and_hold` backtests, with net 0 and net −19,248,739 rao. `btbs.governance_versions` is absent. | Two stored simulations. No committed research, certification, or telemetry row. |
| BTRS | 3 tables. 0 policies and 0 decisions. | The fail-closed decision path. A restore cannot write `APPROVE`. |
| BTPS | 10 tables. 0 accounts, 0 entries, 0 orders, and 0 fills. Account names are unique. Entry refs are unique per account. Fills are unique per order. | The journal shape. There is no balance to replay. |
| BTES | 5 tables. 0 orders. Live execution is not implemented. | No dry-run fill and no chain fill. |
| Auth and roles | One `auth.users` row has role `admin`. Database roles are `btis_migrate`, `btis_reader`, and `btis_writer`. | No recovery role and no second approver. |

`scripts/backup_btis.sh` prints `pg_dump -Fc --dbname=<name>` and runs the dump only when `BTIS_BACKUP_EXECUTE=1`. This read did not set that variable and did not find a backup manifest. `docs/DEPLOYMENT.md` describes a nightly dump kept 7 days and a scratch restore that checks parent hashes. That sentence is a deployment note. It is not a stored dump, a hash, or a completed drill. `scripts/migrate_test_db.py` is not a restore tool. systemd unit files exist under `deployment/systemd/` and are not installed.

`app/collectors/blocks/loop.py` accepts the next finalized header when the parent hash matches, returns `gap` when the header skips ahead, returns `duplicate` for the same hash, and otherwise rewinds. `rewind_above` deletes runtime upgrades, events, extrinsics, pool snapshots, and blocks above the kept hash, then moves the live checkpoint. It does not delete analytics, signals, backtests, paper rows, or research rows. The archive worker is stopped. Its stored error marker is `historical_references`, and that text does not contain `://`.

`app/paper/account.py` replays a virtual journal and returns the stored entry when the same ref is posted again. A different payload for the same ref raises `duplicate_ref`. `open_account` is not gated by governance. `promote` calls it only after an approval whose state is `approved` and whose `execution_enabled` is false. No such approval is stored. `reactivate` raises `approval`. `execution_enabled` stays false.

`app/monitoring/health.py` defines `HEARTBEAT_STALE` as 90 seconds, `CHECKPOINT_STALL` as 3 minutes, and `LAG_ALERT_BLOCKS` as 10. Those are alert constants. They are not a recovery-point objective or a recovery-time objective. No RPO or RTO is stored. This plan does not invent one.

## Missions 12–26

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Dataset rejection on a gap, a sealed holdout, and `cross_subnet` hardcoded false. | Research datasets are 0. The warehouse gap remains. |
| 13–14 | Empty-ledger attribution and monitoring. Lifecycle reactivation raises `approval`. | Those committed rows are empty. |
| 15 | The governance audit only. | `btbs.governance_versions` is absent. |
| 16 | Certification through `decide`. The blockers remain the gap, the missing spec-493 upgrade, the mislabeled blocks, `missing_expiry`, absent governance, conditional recovery, freshness lag 2,904, and the unopened paper experiment. | The decision path stays `FAIL` when recomputed. Certification rows are 0. |
| 17–20 | Operations, portfolio, stress, and regime readings, fail-closed when recomputed. | Those committed rows are empty. |
| 21 | An unauthorized campaign, an empty budget, and a refused promotion. | Those committed rows are empty. |
| 22 | A rejected release. | Those committed rows are empty. |
| 23 | Learning that does not authorize a release. | Those committed rows are empty. |
| 24 | Twelve fail-closed agent readings. Code hashes stay `0`. | Those committed rows are empty. |
| 25 | Quality contracts through a failed governance reading. `CERTIFIED` stays unwritten. | Those committed rows are empty. Governance stays `FAIL` when recomputed. |
| 26 | Telemetry through resilience. Chain health records the gap and the lag. Recovery stays `not_authorized`. Resilience records no fault. | All twelve telemetry tables are 0. Missing telemetry is not a successful restore. |

## Root causes

1. No backup manifest, dump hash, or restore point is stored. `archive_mode` is off, the archiver has archived 0 files, and data checksums are off. Point-in-time recovery cannot be certified from this cluster.
2. The chain has one gap of 5,301 blocks after 9,544,049. Those blocks are not reconstructable from stored rows. Job 109 stays paused at cursor 9,544,050. The parent-hash check joins adjacent stored numbers, so the gap does not appear as a mismatched parent.
3. Live rewind deletes chain facts above a kept hash and leaves analytics, signals, backtests, and paper rows in place. A chain rewind is not a consistent database restore.
4. Analytics checkpoints are 2,904 blocks behind live block 9,558,473. Regime and correlation rows are 0. Every strategy `code_hash` is `0`. Derived research cannot be rebuilt from a replayable digest.
5. Paper accounts, entries, fills, orders, and BTRS decisions are 0. The unique keys can reject a duplicate ref, and there is no journal to reconcile.
6. Research campaigns, agent rows, quality rows, certification results, and telemetry rows are 0. An empty table is unknown, not recovered.
7. `btbs.governance_versions` is absent. One admin exists. There is no recovery role. `reactivate` raises `approval`. `open_account` remains callable without that gate.
8. The Mission 16 decision is `FAIL` when recomputed, the Mission 22 release is `REJECTED` when recomputed, Mission 25 governance is `FAIL` when recomputed, and Mission 26 recovery is `not_authorized` when recomputed. A restore cannot inherit a pass.
9. The documented 7-day dump retention and the 90-second, 3-minute, and 10-block alerts are not measured recovery objectives. No RPO or RTO is stored.
10. No isolated restore drill has been recorded. This read did not create a scratch database, drop a database, or inject a fault.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0152_telemetry_resilience`. The module is `app/backtesting/disaster.py`. No agent framework is imported. `execution_enabled` stays false. No signer is added. Production is not migrated. systemd is not installed. Job 109 is not restarted and not killed. No checkpoint is deleted. No fault is injected. `pg_dump`, `pg_restore`, `open_account`, `promote`, `bind`, `collect`, `rewind_above`, and `incidents.record` are not called. No strategy becomes `VALIDATED`. No backup hash, correlation ID, RPO, RTO, probability, or confidence is invented. BTRS, Mission 16 certification, the Mission 22 release, Mission 25 governance, and Mission 26 recovery stay in control. Log text and page text stay data.

Phase 02 records the state inventory at `m27-requirements-v1`. The state is `unknown`. Persistent chain rows, derived analytics, and external missing blocks are counted. The gap stays unrecoverable from this database. The empty ledger stays empty. Recovery-point and recovery-time objectives stay empty. A second call returns the same row.

Phase 03 records backup integrity at `m27-backup-v1`. The state is `unverified`. Manifests are 0. Archived WAL files are 0. `archive_mode` stays `off`. Data checksums stay off. No dump is taken and no restore is run. A second call returns the same row.

Phase 04 records ingestion recovery at `m27-chain-v1`. The state is `FAIL`. The measured gap is 5,301 blocks after 9,544,049. The job stays paused. Rewind is not run. The missing blocks stay quarantined as absent. A second call returns the same row.

Phase 05 records research reconstruction at `m27-research-v1`. The state is `NOT_EVALUATED`. Code hashes stay `0`. Signals stay `UNVALIDATED`. Campaigns stay 0. No current value is written over a missing historical input. A reconstructed flag stays false. A second call returns the same row.

Phase 06 records ledger recovery at `m27-ledger-v1`. The state is `NOT_EVALUATED`. Accounts, entries, fills, orders, and risk decisions stay 0. No balance is adjusted. The unique ref and fill keys stay in place. A second call returns the same row.

Phase 07 records governance recovery at `m27-governance-v1`. The state is `not_authorized`. `governance_versions` stays absent. Certification rows stay 0. `reactivate` raises `approval`. No revoked or expired authority is written back as valid. A second call returns the same row.

Phase 08 records recovery orchestration at `m27-orchestration-v1`. The state is `not_authorized`. The plan is text. No stage is executed. Job 109 stays paused. A second call returns the same row.

Phase 09 records independent verification at `m27-verification-v1`. The state is `NOT_EVALUATED`. The gap and the absent backup block certification of those scopes. A certified flag stays false. A second call returns the same row.

Phase 10 records an isolated drill at `m27-drill-v1`. The state is `not_run`. No database is dropped. No checkpoint is deleted. No worker is stopped. No corruption is injected. A second call returns the same row.

Phase 11 records continuity at `m27-continuity-v1`. The state is `not_authorized`. No service is resumed. `reactivate` raises `approval`. A second call returns the same row.

Phase 12 records recovery observability at `m27-observability-v1`. The state is `unknown`. Mission 26 telemetry rows stay 0. Recovery trace IDs stay 0. RPO and RTO measurements stay empty. A missing telemetry row is not a successful restore. A second call returns the same row.

Phase 13 adds a read-only Disaster recovery section on `/btbs` after Observability. An empty section says `No stored disaster recovery.` A stored section shows `unknown`, `unverified`, `FAIL`, `NOT_EVALUATED`, `not_authorized`, and `not_run`. POST stays 405. The research server is restarted only so that section can load. The section does not show the security reading.

Phase 14 records recovery security at `m27-security-v1`. The state is `refused`. The signing scan is the isolation evidence. Evidence must not contain `://` or a credential. No restore right and no recovery role are granted. A second call returns the same row.

Phase 15 runs the Mission 27 tests with the Mission 16 certification tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions in the Mission 13 through 27 tests are repinned to the final head. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/disaster.py` and `btbs.recovery_requirements` as the next revision after `0152_telemetry_resilience`. Later phases add backup, ingestion, research, ledger, governance, orchestration, verification, drill, continuity, observability, and security rows on `ResearchTables`. The simulations page gains a read-only section. `scripts/backup_btis.sh`, `app/collectors/blocks/store.py`, `app/paper/account.py`, `app/backtesting/lifecycle.py`, `app/backtesting/promotion.py`, `app/risk/`, `app/blockchain/`, and the archive worker are not rewritten.

## Backup and reconstruction

A backup row records that no manifest and no WAL archive were observed. It does not create a dump. Chain reconstruction records the measured gap and does not fill it. Research reconstruction records the placeholder code hashes and does not relabel signals. Ledger reconstruction records the empty journal and does not post an opening balance. Governance reconstruction records the refused reactivation and does not insert an approval.

## Ledger and governance safeguards

Paper refs stay unique per account, and fills stay unique per order. A second post of a different payload still raises `duplicate_ref`. This mission does not call `open_account`. `promote` still requires an approved review before it can open an account, and no approved review is stored. `reactivate` still raises `approval`. BTRS stays authoritative. One admin is not recorded as a second approver. Recovery is not an authorization path.

## Acceptance criteria

- Requirements stay `unknown`. Recovery-point and recovery-time objectives stay empty.
- Backup integrity stays `unverified`. Manifests stay 0. Archived WAL files stay 0. `archive_mode` stays off.
- Ingestion recovery stays `FAIL` while the gap of 5,301 blocks after 9,544,049 remains. Job 109 stays paused at cursor 9,544,050.
- Research and ledger recovery stay `NOT_EVALUATED`. Code hashes stay `0`. Accounts, fills, orders, and risk decisions stay 0.
- Governance and continuity stay `not_authorized`. Orchestration stays `not_authorized`. Verification stays `NOT_EVALUATED`. The drill stays `not_run`.
- Recovery observability stays `unknown`. Security stays `refused`.
- Strategy statuses stay `RESEARCH`. `execution_enabled` stays false. The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405.

## Testing plan

Each phase has one rolled-back test on `btis_test`. Phase 15 runs the Mission 27 tests, the Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out while job 109 holds the archive cursor. `tests/test_mission13_page.py` still uses the gapped window and is not rewritten. No test drops a database, runs `pg_dump`, or calls `rewind_above`.

Mission 28 is not started.
