# Mission 29 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0176_security_assurance`. No application code, migration, or test was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused. No load test, `ANALYZE`, `VACUUM`, or server-setting change was run.

There is no performance-engineering module, no measured latency or throughput baseline, and no infrastructure price. A stored row with `result_is_performance = false` is not a performance claim. Missing telemetry stays unknown.

## Inventory

| System | Stored state | What a later performance phase can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,787, 493 = 9,064. Spec 494 = 0. Parent hashes null = 0. One gap of 5,301 blocks after 9,544,049. Job 109 is the only collection job and is `paused` at cursor 9,544,050. Checkpoint `backfill_109` is 9,544,049. `live_blocks` is 9,558,473. Events 2,287,042. Extrinsics 188,632. Pool snapshots 1,452,411. One runtime-upgrade row reaches spec 492. | Finalized subscription, a 24-block fetch, and one commit per stored block. The gap is not filled. No blocks/sec reading is stored. |
| BTAS | Analytics checkpoints for trades, candles, flows, whales, anomalies, liquidity, market overviews, and subnet analysis are all 9,555,569. That is 2,904 blocks behind `live_blocks`. Those 2,904 blocks contain 576,932 events. Candles 90,112. Market transactions 13,220. Liquidity estimates 6: 1 null `price_impact`, 5 zeros. Regimes 0. Correlations 0. Technical indicators 0. Trading features 0. There is no `btas` schema. | Incremental checkpoints. The feature builder is not on the analytics pass. No feature time, cache hit rate, or recompute volume is stored. |
| BTSS | 12 strategies, all `RESEARCH`. 12 versions, every `code_hash` is `0`. 1,536 signals, all `UNVALIDATED`, and all 1,536 have a null expiry. Watermark `btss_registry` is 9,555,569, the same 2,904 blocks behind the stored head. | The publish watermark. No signal-evaluation latency is stored. |
| BTBS | 2 completed runs, ids 80 and 82. Both have `execution_enabled` false and `result_is_performance` false. Campaigns, certification results, agent contracts, quality benchmarks, telemetry contracts, recovery requirements, and security rows are 0. `btbs.governance_versions` is absent. `learning_costs` is a research-calibration table, not an infrastructure price. | Deterministic seeds on the run row. No wall time, CPU-hours, or backtests/hour reading is stored. |
| BTRS | 0 policies and 0 decisions. | The synchronous reject path. No decision latency, timeout count, or stale-input count is stored. |
| BTPS | 0 accounts, entries, orders, and fills. | Journal replay and reconciliation on each append. No fill latency or reconciliation duration is stored. |
| BTES | 0 orders. Unsigned preparation refuses a signature and refuses `execution_enabled`. | The dry-run gate. No preparation time is stored. |
| Auth | 1 user. Roles stay `viewer` and `admin`. | No workload identity and no permission expiry. This audit did not print the user. |
| PostgreSQL | Server 14.24. Database size 4,767,264,091 bytes. Largest relation `subnet_pool_snapshots_b0009000000` is 2,259,542,016 bytes. Events partition 619,798,528 bytes. Extrinsics partition 292,962,304 bytes. `shared_buffers` 16,384 × 8 kB. `effective_cache_size` 524,288 × 8 kB. `work_mem` 4,096 kB. `maintenance_work_mem` 65,536 kB. `max_connections` 100. Autovacuum on. `track_io_timing` off. `pg_stat_statements` is absent. `wal_level` replica. `archive_mode` off. `data_checksums` off. 388 visible relations have `n_live_tup` 0, `n_dead_tup` 0, and no analyze or autovacuum timestamp. Indexes: auth 5, btis 290, btss 20, btbs 334, btrs 6, btps 16, btes 8. | The sizes and the settings above. No query plan, lock wait, or statement latency is stored. Planner statistics are not usable. |
| Processes | The research server is running on 127.0.0.1:8766. Live, backfill, analytics, paper, and backtest workers are not running. The unit files under `deployment/systemd/` are not installed. The newest stored `live` health sample is 2026-11-22 02:17:41 America/New_York. Operational incidents are 0. | Health samples and advisory locks. No CPU, RAM, or I/O sample is attached to a workload. |

Database roles are `btis_migrate`, `btis_reader`, and `btis_writer`. None is a superuser. This read connected as the migrate role. `btis_writer` still has `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on `auth.users`. That grant was not changed.

## Verified prior missions

Specified behavior and stored behavior are different. The recorders below exist in code. Their committed rows are 0, so a page that only reads committed rows stays empty. Recomputing them is fail-closed and was not repeated in this audit except where the acceptance notes already record the state.

| Mission | Verified in code | Stored now |
| --- | --- | --- |
| 12–15 | Gap rejection, dataset seal, and monitoring. Parent-hash freshness joins only `block_number - 1`, so the 5,301-block hole does not fail that check. | The hole is still the only gap. |
| 16 | `certify_latency` stores ingestion, analytics, signal, risk, and paper latency as `NOT_EVALUATED` with evidence `not measured`. No throughput target is written. | Certification rows are 0. |
| 17–23 | Operations through learning, including `learning_costs` with learned impact forced null. Resource budgets stay empty when recomputed. | Those committed rows are empty. Campaigns are 0. |
| 24 | Agent roles abstain. Timeouts, memory quotas, and seeds stay empty. No tool is granted. | Agent contracts are 0. |
| 25 | `qa_benchmarks` stays `NOT_EVALUATED`. A fabricated fixture is rejected. | Quality benchmark rows are 0. |
| 26 | Telemetry stays `unknown` when recomputed. The service-objective reading cites a 90-second heartbeat, a 180-second checkpoint stall, and a 10-block lag alert, then leaves the objective and the error budget empty. | Telemetry rows are 0. |
| 27 | Recovery stays fail-closed. No dump, no restore, and no measured recovery time. | Recovery rows are 0. |
| 28 | Zero-trust readings stay fail-closed. RPC trust is `FAIL` while the gap remains. Assurance does not authorize live trading. | Security rows are 0. Head is `0176_security_assurance`. |

`docs/ARCHITECTURE.md` still describes four processes that share one database and do not share an event loop: live ingestion, backfill, analytics, and a read-only API. The code matches that split. Live collection and analytics are not running, so the split is not a live capacity measurement.

## What the hot paths actually do

Ingestion fetches finalized headers on one subscription. `CollectionSettings` defaults `live_concurrency` and `backfill_concurrency` to 1, and `retry_forever` must stay false. Catch-up and historical range both fetch 24 heights with `asyncio.gather`, then commit each block in its own transaction. Assembling one height reads the runtime spec, the block, the events, `get_all_dynamic_info`, `current_alpha_price_all`, and the `Swap.FeeRate` map. Reconnect delay starts at 15 seconds and caps at 600 seconds. A parent mismatch can rewind later chain facts. This audit did not call that rewind. Job 109 remains paused, so no throughput gain is available to measure.

Analytics is one ordered pass: trades, candles, flows, whales, then anomalies. Regimes, correlations, and scores run only when those settings are present. Each stream starts at its checkpoint and stops before an unsupported spec. The pass loads the blocks and events for the pending window into the session. The pending window is the measured 2,904 blocks and 576,932 events. `app/processing/features.py` can build a versioned feature row with `source_max_block`, and the table allows `availability_basis` of `block_time` or `ingest_time`. The analytics command does not call that builder. Indicator rows and feature rows are 0. There is no cache-hit counter and no invalidation record.

Backtests walk stored blocks in order. `load_stored_actions` is the existing `session.execute` in `app/backtesting/runner.py`. A new performance module must not add another one. Quote fetches are read-only runtime calls, gated by a semaphore. The default `quote_concurrency` is 1, with at most 200 rounds and 2,000 quotes in a run. Two completed runs are stored. Their `result_is_performance` flag is false. This audit did not start a third run.

Research agents, campaigns, and quality benchmarks have columns for timeout, memory, concurrency, and cost. The recorders store those columns empty and do not start a worker. Advisory locks keep a second live, backfill, or analytics process out. There is no admission queue, fairness policy, cancellation token, or starvation detector.

`app/risk/decision.py` returns APPROVE, REDUCE, or REJECT in-process. It has no timeout and no latency sample. A request with `execution_enabled` is rejected as `execution_disabled`. Paper posting replays the journal and calls `reconcile` before the new entry. The journal is empty. The paper command refuses a database whose name does not end with `_test`. BTES prepare refuses a signature and refuses live submit. Nothing in this audit signed or submitted.

Connections are mostly `NullPool`: live, backfill, research API, health, and the backtest command. The analytics command uses the default pool. Health pings with a 5-second connect timeout. There is no measured pool wait.

## Missing performance capabilities

1. No versioned profile, benchmark fixture, environment fingerprint, or percentile latency is stored. Mission 16 latency and Mission 25 benchmarks stay unevaluated when recomputed.
2. `pg_stat_statements` is not installed and `track_io_timing` is off, so SQL and I/O latency cannot be read from the server.
3. Planner statistics are empty. `reltuples` on the large partitions is `-1`, which is PostgreSQL's unknown value. No analyze timestamp is stored.
4. Ingestion throughput is not measurable while job 109 is paused and the 5,301-block gap remains. A blocks/sec figure would be an invention.
5. The analytics pass has a known pending input of 576,932 events and no stored duration.
6. Feature computation, cache reuse, and indicator refresh are not on the running pipeline. Their tables are empty.
7. Backtests are not scheduled. There is no parallel-versus-serial equivalence result.
8. Agent and worker budgets are empty. No CPU, memory, or concurrency limit is approved.
9. BTRS and BTPS have no latency sample because they have no stored decisions or fills.
10. Capacity and cost have no forecast, no uncertainty band, and no price. `learning_costs` must not be reused as a price list.
11. Regression detection has no baseline. Missing telemetry is not a healthy service.
12. No dashboard section shows performance measurements. The research page ends at Security assurance.

## Root causes

1. Performance work was specified as later missions, and the implemented missions store fail-closed readings instead of timings. That is why every latency column that exists is null or `NOT_EVALUATED`.
2. The archive job is paused at the gap. Throughput, replay, and completeness cannot move together until that gap is an explicit, approved collection decision. This mission does not resume the job.
3. Analytics and strategy watermarks stop at 9,555,569 while `live_blocks` is 9,558,473. The workers that would close that 2,904-block lag are not running, and the unit files are not installed.
4. The database has about 4.44 × 10^9 bytes of relations and 128 MiB of `shared_buffers`, with no statement statistics and no analyze record. Query-plan advice would be a guess.
5. Each historical block is fetched in a batch of 24 and committed alone. That shape is visible in code. Its cost is not measured, so changing it now would be ungrounded.
6. The parent-hash check only compares stored neighbors. A later performance page must not treat a healthy parent check as proof that the gap is gone.
7. Research recorders leave budgets, timeouts, seeds, and prices empty on purpose. Filling them with a round number would violate the earlier missions.
8. `execution_enabled` is hard-false on the paper, risk, and execution paths. A latency shortcut that skips BTRS or changes a fill would break that invariant.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0176_security_assurance`. The module is `app/backtesting/performance.py`. It records measurements it can actually read and leaves every other number null. It does not start a worker, resume job 109, call `collect`, `rewind_above`, `open_account`, `promote`, `bind`, or `incidents.record`, or import a profiler package. `execution_enabled` stays false. Evidence text must not contain `://` or a credential.

```text
record_requirements → record_profile → record_storage → record_ingestion_capacity
        → record_feature_performance → record_backtest_performance → record_schedule
        → record_decision_performance → record_forecast → record_cost
        → record_regression → record_load → page → record_performance_assurance
```

The page reader stops before the assurance row. A missing sample stays null. A clear signing scan, an empty incident table, and a parent-hash `HEALTHY` result do not become a performance pass.

## Proposed phases

Phase 02 records requirements at `m29-requirements-v1`. The state is `NOT_EVALUATED`. It cites the existing 90-second heartbeat, 180-second checkpoint stall, and 10-block lag alert. Latency, throughput, CPU, memory, and storage objectives stay null. No new SLO number is written. A second call returns the same row.

Phase 03 records the profiling registry at `m29-profile-v1`. The state is `NOT_EVALUATED`. It records that `pg_stat_statements` is absent and `track_io_timing` is off. Percentiles, fixture counts, and a baseline hash stay null. No fixture block is fabricated. A second call returns the same row.

Phase 04 records storage at `m29-storage-v1`. The state is `NOT_EVALUATED`. It stores the measured database size, the largest relation size, the index counts, and the fact that analyze timestamps are absent. It does not create an index, run `ANALYZE`, or change `shared_buffers`. A second call returns the same row.

Phase 05 records ingestion capacity at `m29-ingestion-v1`. The state is `FAIL`. The measured gap stays visible, job 109 stays paused, and the throughput number stays null. The code facts are batch 24 and one commit per block. The job is not resumed. A second call returns the same row.

Phase 06 records feature and analytics performance at `m29-features-v1`. The state is `NOT_EVALUATED`. It stores the 2,904-block pending window and the 576,932 pending events, the empty feature and indicator tables, and a null duration. It does not run the analytics pass. A second call returns the same row.

Phase 07 records backtest performance at `m29-backtest-v1`. The state is `NOT_EVALUATED`. It stores the two completed runs, `result_is_performance` false, and `quote_concurrency` default 1. Wall time and a parallel-equivalence result stay null. It does not start a run. A second call returns the same row.

Phase 08 records scheduling at `m29-schedule-v1`. The state is `not_authorized`. Advisory locks are cited. Concurrency, memory, CPU, and timeout budgets stay null. No worker is started. A second call returns the same row.

Phase 09 records risk and paper performance at `m29-decisions-v1`. The state is `NOT_EVALUATED`. Decision, order, fill, and account counts stay 0. Latency stays null. `open_account` is not called, and `evaluate` is not wrapped. A second call returns the same row.

Phase 10 records capacity at `m29-forecast-v1`. The state is `NOT_EVALUATED`. The forecast, the lower band, and the upper band stay null. The stored sizes may be cited as observations. No growth rate is invented. A second call returns the same row.

Phase 11 records cost at `m29-cost-v1`. The state is `unverified`. No price is stored. `learning_costs` is not a price source. Unit cost stays null. A second call returns the same row.

Phase 12 records regression detection at `m29-regression-v1`. The state is `unknown`. There is no baseline, so no regression is declared and no healthy state is stored. A second call returns the same row.

Phase 13 adds a read-only Performance section on `/btbs` after Security assurance. An empty section says `No stored performance engineering.` A stored section shows `NOT_EVALUATED`, `FAIL`, `not_authorized`, `unverified`, and `unknown`. POST stays 405. The section does not show the assurance reading. The research server is restarted only so that section can load.

Phase 14 records load and stress at `m29-load-v1`. The state is `not_run`. No injection, no database drop, and no stress run is performed. A clear signing scan is not a load test. A second call returns the same row.

Phase 15 records assurance at `m29-assurance-v1` only after the page test has run. The state is `not_authorized`. Certified stays false. Scope stays the research database. No live trading is authorized. Acceptance then runs the Mission 29 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, and rolls back. Schema tests that expect revision `0005` stay unchanged. `tests/test_mission13_page.py` is not rewritten. `tests/test_service_recovery.py` is not run. Older alembic assertions in the Mission 13 through 29 tests are repinned to the final head. Job 109 is left paused.

## Affected files

Phase 02 adds `app/backtesting/performance.py`, `btbs.performance_requirements`, and revision `0177_performance_requirements`. Later phases add profile, storage, ingestion, features, backtest, schedule, decisions, forecast, cost, regression, load, and assurance tables on `ResearchTables`. The simulations page gains one read-only section. Grants stay writer DML, reader SELECT, and writer sequence. Downgrade refuses when rows exist.

These files are not rewritten: `app/collectors/`, `app/analytics/pipeline.py`, `app/processing/features.py`, `app/backtesting/runner.py`, `app/risk/decision.py`, `app/paper/account.py`, `app/execution/`, `app/blockchain/`, `pyproject.toml`, and the archive worker. No index migration and no PostgreSQL setting migration is proposed. A later change to batch size, pooling, or indexes needs its own measured approval.

## Benchmark plan

A benchmark is not run in Phase 01. When a later approved phase measures something, the row must carry the rule version, the alembic head, the PostgreSQL version, the cited setting values, the block range, and the operator. A percentile without those fields is refused. No block, signal, or quote is fabricated. The known-invalid case remains the stored gap. Enabling `pg_stat_statements` or `track_io_timing`, running `ANALYZE`, or raising `quote_concurrency` is outside this plan until a separate approval names that change.

Equivalence checks, when eventually approved, compare a serial walk with a bounded parallel walk of the same stored range and the same seed. They do not change fills, risk verdicts, or checkpoints. This audit does not define a numeric tolerance, because no paired runs exist.

## Optimization candidates

These are candidates, not approved edits.

- Measure the analytics pass over the pending 576,932 events before changing `_events` or the per-event lifecycle lookup.
- Measure one-commit-per-block against the existing 24-block fetch before grouping commits. Grouping commits must keep the checkpoint on the last committed block.
- Leave the RPC shape as the methods already used by `assemble`. Do not add a method that is not in `docs/BLOCKCHAIN_INTEGRATION.md`.
- Treat `NullPool` and the 128 MiB `shared_buffers` as environment facts. Changing either one is a deployment change.
- Ask for `ANALYZE` only as an approved maintenance action. Empty planner stats explain why an index proposal would be premature.
- Keep the gap visible. Do not change the parent-hash join so that a missing span looks healthy.
- Leave features unwired until a caller and a point-in-time test exist. An empty feature table is not a cache to tune.
- Leave `quote_concurrency` at 1 until a read-only sample is approved. The 2,000-quote cap stays.
- Leave the paper replay as it is while the journal is empty. There is no measured reconciliation cost to optimize.
- Do not resume job 109, install the systemd units, or start the live collector as a performance experiment.

## Safeguards

`execution_enabled` stays false on every new row. BTRS remains the risk gate. Paper fills and ledger replay stay unchanged. Agents gain no tool. The writer grant on `auth.users` is recorded and not changed. New tables stay off `BtbsBase`, so revision `0005` does not create them. The new module does not call `session.execute`. Evidence does not contain an endpoint or a secret. Assurance does not write `CERTIFIED` and does not authorize live trading.

## Acceptance criteria

- Requirements, profile, storage, features, backtests, decisions, and the forecast stay `NOT_EVALUATED`, with null objectives, percentiles, durations, and bands.
- Ingestion capacity stays `FAIL` while the gap and the paused job remain, and the throughput value stays null.
- Scheduling stays `not_authorized`. Cost stays `unverified`. Regression stays `unknown`. Load testing stays `not_run`. Assurance stays `not_authorized`.
- Strategy statuses stay `RESEARCH`. Paper accounts stay 0. `execution_enabled` stays false.
- The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405.
- Committed performance rows are 0 after the tests. Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049.
- No production database is migrated and no destructive test is run.

## Open questions

1. A numeric SLO is not proposed. One can be stored only after a measured baseline and an explicit approval of that number.
2. Enabling statement statistics or collecting planner statistics on `btis_test` is a server change. It is not part of Phases 02–15 unless a later approval says so.
3. No infrastructure price was found. Cost stays unverified until a price source is supplied.
4. Closing the block gap and the 2,904-block analytics lag is collection work. Mission 29 does not start it.

Mission 30 is not started.
