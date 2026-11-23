# Mission 16 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0036_monitoring_lifecycles`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. The archive backfill already running as job 109 was left running. The research server on 127.0.0.1:8766 was left running.

## Inventory

| System | Stored state | Certification evidence |
| --- | --- | --- |
| BTIS | 10,923 blocks, 9,541,914–9,558,473. One gap of 5,637 blocks, 9,543,714–9,549,350. Database size 4.4 GB. `live_blocks` is 9,558,473. Job 109 is `paused` at cursor 9,543,714 after the archive historical budget was exhausted. | Blocks, extrinsics (182,860), events (2,217,638), and pool snapshots (1,409,067) through the stored heights. The chain is not continuous. |
| BTAS | Eight analytics checkpoints are 9,555,569, which is 2,904 blocks behind `live_blocks`. 247 distinct five-minute buckets. Regimes 0. Correlations 0. Six quotes. | Candles and flows through the checkpoint. No regime or correlation row. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve versions, each version `0` and code hash `0`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. | The stored decisions. The code hash is not a digest. |
| BTBS | Two completed `buy_and_hold` runs. Folds 0. Research datasets, approvals, and Mission 14 monitor rows are 0. | The two runs. No frozen out-of-sample P&L. |
| BTRS | 0 policies and 0 decisions. | The fail-closed code path. No stored approval. |
| BTPS | 0 accounts and 0 entries. `open_account` does not read an approval. | No paper ledger. |
| BTES | 0 orders. `app/execution` has no `import bittensor` and no `submit_` call. | No dry-run order is stored. |

`tests/test_mission10_isolation.py` passed on this read: 2 tests, 0.11 seconds. It scans source. It does not open the chain.

## Missions 06–15

| Mission | Code present | Acceptance evidence | This read |
| --- | --- | --- | --- |
| 06 BTBS | `app/backtesting/runner.py`, metrics, ledger, quote model, simulations page | `docs/PROGRESS.md` records Phase 06 on 2026-11-22. Runs 80 and 82 remain. | Implemented. Not re-certified today. |
| 07 BTRS | `app/risk/decision.py`, `app/risk/paper.py` | Phase 05 on 2026-11-22. Eight tests were recorded. The decision table is empty now. | Implemented. No stored decision. |
| 08 BTPS | `app/paper/account.py`, signal, worker | Phase 08 on 2026-11-22. Sixteen tests were recorded. Accounts are empty now. | Implemented. `open_account` is ungated. |
| 09 BTES | `app/execution/unsigned.py`, lifecycle, store | Phase 08 on 2026-11-22. Twenty-eight tests were recorded. Orders are empty now. | Implemented. Live execution is not implemented. |
| 10 | `docs/mission10/REPORT.md`, isolation, math, lineage, recovery | The report records the suite that passed on 2026-11-22. | Isolation was re-run today and passed. The rest was not re-run. |
| 11 | `app/monitoring/status.py`, freshness, incidents, `docs/mission11/REPORT.md` | The report records the suite that passed on 2026-11-22. Incidents are 0. | Implemented. Health was not re-scored today. |
| 12 | `app/backtesting/dataset.py` through `promotion.py`, `docs/mission12/REPORT.md` | The report records the suite that passed. Datasets and approvals are 0 after rollback. | Implemented. `cross_subnet` stays false. |
| 13 | Portfolio, allocation, risk gate, rebalance, experiment, attribution | `docs/mission13/REPORT.md`. Those tables are empty after rollback. | Implemented. No open experiment. |
| 14 | Baseline through alerts and the monitor section on `/btbs` | `docs/mission14/REPORT.md`. Twenty-four tests passed on 2026-11-22. Monitor tables are empty. | Implemented. A fresh reading would be `INSUFFICIENT_DATA` because the journal is empty. |
| 15 | `docs/mission15/READINESS_AUDIT.md` only | Phase 01 audit. No `app/backtesting/governance.py`. `btbs.governance_versions` is absent. | Not implemented. |

## Root causes

1. Job 109 stopped at block 9,543,713 because the archive endpoint exhausted `historical_references`. The process is still retrying. The research chain therefore has one gap of 5,637 blocks.
2. Analytics were not run over the new blocks or the 2,904-block lag. Regimes and correlations have no rows. Five-minute history is 247 buckets, short of the 289-bucket gate.
3. No fold stores a test P&L. No fee rate is stored on a comparison. No risk decision approves a buy. Every stored signal has a null expiry.
4. Mission 15 gates were not built. Strategy code hashes are `0`. `promote` refuses a review that is not `approved`, and the hardcoded cross-subnet failure keeps current reviews refused. `open_account` can still open a simulated account without that review.
5. The paper journal, the risk decision table, and the dry-run order table are empty, so an end-to-end fill cannot be reconciled from stored rows.
6. No certification table exists. A missing test has nowhere to be stored as `NOT_EVALUATED`, so a later page could be read as silence rather than a failed gate.

## Proposed architecture

Stay on `btis_test`. New certification rows use `ResearchTables`, so revision `0005` does not create them. `execution_enabled` stays false. No signer is added. Production is not migrated. Job 109 is not restarted and not killed by the certification writer.

States are `PASS`, `CONDITIONAL`, `FAIL`, and `NOT_EVALUATED`. A missing critical test is stored as `NOT_EVALUATED` or `FAIL`. It is never stored as `PASS`.

Phase 02 writes the requirement registry and one `NOT_EVALUATED` row per critical requirement. It records no `PASS`. Policy version `m16-cert-v1`. A second call returns the same rows.

Phase 03 reads the stored blocks, the one gap, job 109, the spec counts, and the checkpoints. Continuity is `FAIL` while the gap is 5,637. Duplicate prevention and runtime support are checked from stored rows and the existing spec gate `{491, 492, 493}`. No block is fabricated. The archive retry stays outside this writer.

Phase 04 checks the fee identity `gross_input_rao * fee_rate // 65535` against stored quotes where a fee rate is on the pool snapshot. A quote with no stored fee rate stays `NOT_EVALUATED`. `measure(())` and `describe(())` are the empty-ledger reference. Sharpe stays empty while `btbs.risk_free_per_period` is null. No CUSUM and no price-impact formula is added. Run 82 is not copied into a certification P&L.

Phase 05 traces one stored buy at the analytics checkpoint through BTRS, governance, and paper. The stored result is the existing `missing_expiry` rejection. Governance is `FAIL` because Mission 15 is absent. No paper account is opened. The trace does not call `open_account`.

Phase 06 re-runs the existing recovery tests that roll back, on `btis_test` only. It does not drop schemas, does not run the revision-`0005` schema tests, and does not kill job 109. The observed archive budget failure is stored as evidence of rate-limit behavior. Checkpoint corruption is not injected into the live checkpoint.

Phase 07 records the current freshness reading from `app.monitoring.status`. Analytics lag of 2,904 blocks stays a stale-data finding. Recovery time is `NOT_EVALUATED` until a restart is timed. No service objective number is invented. Incident deduplication reuses `record`.

Phase 08 re-runs the isolation scan and checks that paper and execution do not import bittensor or call submit. The ungated `open_account` and the missing Mission 15 approval are stored as `FAIL`. Suspended reactivation already raises `approval` in Mission 14. Secrets are not written into the report.

Phase 09 stores measurements that this mission actually takes. A number that was not measured is `NOT_EVALUATED`. The backfill pace observed before the budget failure is evidence of archive behavior, not a throughput target.

Phase 10 does not open an observation period. With no approved strategy, no paper account, and a chain gap, the experiment state is `not_opened`.

Phase 11 adds a read-only Certification section on `/btbs`. An empty section says `No stored certification.` A stored section shows the requirement, the state, and the evidence text. It does not show `PASS` unless that state is stored. POST stays 405.

Phase 12 writes one decision. On the evidence in this audit that decision is `FAIL` for controlled paper trading. It does not authorize live execution. `execution_enabled` stays false.

## Affected files

Phase 02 adds `app/backtesting/certification.py` and `btbs.certification_requirements` plus `btbs.certification_results` as revision `0037`, after `0036_monitoring_lifecycles`. Later phases add evidence columns on those tables rather than a new schema. The simulations page gains a read-only section. `app/paper/account.py` is not wrapped in this mission. `app/blockchain/` gains no signer.

## Mathematical verification

- Fee identity, checked against a stored fee rate: `gross_input_rao * fee_rate // 65535`. A missing rate is `NOT_EVALUATED`.
- Empty paper ledger: `measure(())` leaves net P&L, drawdown, volatility, Sharpe, Sortino, fees, and turnover empty. `describe(())` returns zero closed trades and the reshuffle note.
- Risk budget stays `floor(equity_rao * r / d)` only when both caps are set. They are unset, so the budget line is `risk_budget_not_configured`.
- Allocation identity, when a portfolio row exists: basis points sum to 10,000. No portfolio row is stored now.
- Regime and correlation gates stay 289 closed five-minute buckets and `max(30, ceil(0.8 * n_expected))` pairs. Both are unmet.
- No new estimator is introduced.

## Fault recovery

- Worker stop: job 109 already resumes from cursor 9,543,714. The certification row records that cursor. The test does not start a second backfill.
- Interrupted transaction: existing paper and dry-run tests roll back and leave zero accounts and zero orders. Phase 06 re-runs those files.
- RPC rate limit: job 109 is the observed case. Status `paused`, error recorded on the job. No extra load is sent.
- Duplicate and out-of-order blocks: the historical writer already rejects a conflicting hash and a parent mismatch. Phase 03 reads that code path. It does not delete `live_blocks`.
- Concurrent workers: the existing advisory locks stay the control. Phase 06 does not take the `live_blocks` lock while job 109 holds `backfill_range`.
- Restart during an order: there is no stored order. The case is `NOT_EVALUATED` until a rolled-back fixture exists. No production fault is injected.

## Security and governance

- Isolation scan passed on 2026-11-23.
- `execution_enabled` is false on the stored signals and is constrained false on the research and monitor tables.
- Roles remain `viewer` and `admin`. Research POST `/btbs` is 405.
- Mission 15 approval, revocation, and version invalidation are absent. That is a critical `FAIL`, not a pass.
- `open_account` remains a direct accounting entry. Certification does not call it.
- Reports must not print database URLs, passwords, or endpoint credentials.

## Acceptance criteria

- Phase 02 stores one `NOT_EVALUATED` row per critical requirement and returns the same rows on a second call. No row is `PASS`.
- Phase 03 stores continuity `FAIL` with gap 5,637 and cursor 9,543,714.
- Phase 04 stores the fee check only where a fee rate is stored, and stores the empty-ledger metrics as empty.
- Phase 05 stores the buy trace as `missing_expiry` and opens no account.
- Phase 06 re-runs the rollback recovery tests without dropping schema and without a second archive job.
- Phase 07 stores analytics lag 2,904 and leaves recovery time `NOT_EVALUATED`.
- Phase 08 stores isolation `PASS` and governance `FAIL`.
- Phase 09 stores `NOT_EVALUATED` for every latency that was not measured.
- Phase 10 stores `not_opened`.
- Phase 11 shows those stored states and refuses POST.
- Phase 12 stores the paper-trading decision `FAIL`. Head is the new revision. The chain gap is unchanged unless a separate approved backfill resumes. `execution_enabled` stays false.

## Sequence

02 registry, 03 chain integrity, 04 mathematics, 05 trace, 06 recovery re-run, 07 freshness, 08 security, 09 measurements, 10 closed experiment, 11 page, 12 decision. Each phase starts only after the previous one is approved. Resuming job 109 is a separate data repair and is not folded into these phases.
