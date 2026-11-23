# Mission 17 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0037_certification_requirements`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left running. The research server on 127.0.0.1:8766 was left running.

## Inventory

| System | Stored state | What operations can use |
| --- | --- | --- |
| BTIS | 10,923 blocks, 9,541,914–9,558,473. One gap of 5,637 blocks after 9,543,713. Database size 4.4 GB. Job 109 is `paused` at cursor 9,543,714 on the archive `historical_references` budget. `live_blocks` is 9,558,473. | The stored blocks. The chain is not continuous. |
| BTAS | Candle checkpoint 9,555,569, which is 2,904 blocks behind the live checkpoint. 247 five-minute buckets. Regimes 0. Correlations 0. Six quotes. | Candles and flows through the checkpoint. No regime row. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve versions, each version `0` and code hash `0`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. | The stored decisions. The code hash is not a digest. |
| BTBS | Two completed `buy_and_hold` runs. Folds 0. Research datasets, approvals, and monitor rows are 0. | The two runs. No frozen out-of-sample P&L. |
| BTRS | 0 policies and 0 decisions. | The fail-closed code path. No stored approval. |
| BTPS | 0 accounts and 0 journal entries. `open_account` does not read an approval. | No paper ledger. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run order. |

Certification code is in `app/backtesting/certification.py`. The committed certification tables have 0 rows. When those readings are stored, `decide` returns `FAIL` for controlled paper trading and the evidence ends with `live execution is not authorized`. Signing isolation is the scan that passed on 2026-11-23. `btbs.governance_versions` and `btbs.operational_reviews` are absent.

## Missions 11–16

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 11 | Status, freshness, incidents, and the runbook. `record` deduplicates an open name and evidence. | Incidents are 0. Analytics lag is 2,904 blocks. |
| 12 | Datasets, hypotheses, walk-forward, search, and `review` / `promote`. `cross_subnet` stays false. | Datasets and approvals are 0. |
| 13 | Candidates, portfolio, allocation, risk gate, rebalance, experiment, and attribution. | Those tables are empty. No experiment is open. |
| 14 | Baseline, performance, drift, quality, adaptive block, lifecycle, and alerts. | Monitor tables are empty. A fresh reading is `INSUFFICIENT_DATA` because the journal is empty. `reactivate` raises `approval`. |
| 15 | `docs/mission15/READINESS_AUDIT.md` only. | No governance implementation. |
| 16 | Registry through `decide`, and a read-only Certification section on `/btbs`. Fourteen tests passed on 2026-11-23 and rolled back. | The release decision is not stored. Recomputing it from the same readings is `FAIL`. |

## Root causes

1. Job 109 has not passed block 9,543,713. The archive historical budget is exhausted, so the research chain still has one gap.
2. Analytics were not advanced over the new blocks or the 2,904-block lag. Regimes and correlations have no rows.
3. No paper account, no journal, no out-of-sample P&L, and no approving risk decision are stored. There is no champion position to monitor and no challenger to compare.
4. Mission 15 was not built. Strategy code hashes are `0`. `open_account` can still open a simulated account without an approval. `promote` refuses a review that is not `approved`, and the current reviews cannot reach `approved`.
5. Certification rows expire only when `expires_at` is set. The registry rows have an empty expiry. A renewal has no stored `PASS` to extend, and nothing invalidates a later edit of a code hash that is already `0`.
6. No operating policy, review schedule, report recipient, deployment snapshot, or rollback record exists. The five latency requirements are `NOT_EVALUATED` because they were not measured.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, so revision `0005` does not create them. `execution_enabled` stays false. No signer is added. Production is not migrated. Job 109 is not restarted and not killed. `open_account` is not called. No strategy becomes `VALIDATED` or `PAPER_ACTIVE`. Run 82 is not copied. No approver name is invented. No service objective number is invented beyond the thresholds already in `app.monitoring.health`: lag above 10 blocks, a sample older than 90 seconds, and a checkpoint older than 3 minutes.

Phase 02 records one operational review at `m17-ops-v1`. The review cites the stored BTAS `BLOCKED` reading and the analytics lag. It does not change a strategy configuration. A schedule and a recipient stay empty. A second call returns the same row.

Phase 03 records certification maintenance. The current release decision, once recomputed, is `FAIL`. Renewal of that decision stays `FAIL`. An empty expiry does not become a pass. The code hash `0` is recorded as unverifiable, which invalidates renewal. A second call returns the same row.

Phase 04 records strategy health from the empty journal. Status is `INSUFFICIENT_DATA`. Closed trades are 0, below the existing floor of 2. Net P&L, drawdown, volatility, Sharpe, fees, and turnover stay empty. A short stored loss, including run 82, is not drift. No CUSUM is added.

Phase 05 reuses the Mission 12 dataset and review path. With no accepted dataset stored in this phase's own rows until the test builds one inside a rollback, the improvement record says the out-of-sample P&L, the fee rate, and the approving risk decision are absent. The holdout is not searched. `cross_subnet` stays false.

Phase 06 records a champion–challenger comparison with no champion. The state is `not_compared`. No virtual capital is posted. A higher historical return is not a recommendation. The challenger does not write a strategy status.

Phase 07 records a promotion request that stays `refused`. The reason is that `btbs.governance_versions` is absent and no approval is stored. Reactivation stays refused. The request does not call `promote` or `open_account`.

Phase 08 records rollback as `unavailable`. There is no approved configuration snapshot and no paper position to reconcile. The action is to leave the strategy suspended from promotion. Nothing is restored.

Phase 09 records the measurements that are already stored: analytics lag 2,904, job 109 paused, and recovery time `NOT_EVALUATED`. The five latency rows stay `not measured`. No reliability target is added.

Phase 10 adds a read-only Operations section on `/btbs`. An empty section says `No stored operations.` A stored section shows the review, the `FAIL` renewal, `INSUFFICIENT_DATA`, `not_compared`, the refused promotion, and the unavailable rollback. It does not show a pass that is not stored. POST stays 405.

Phase 11 stores one report from those rows. Delivery status is `not_sent`. No recipient is invented, and no delivery is claimed.

Phase 12 runs the Mission 17 tests with the Mission 16 decision test and the isolation scan. The run rolls back. Schema tests that expect revision `0005` stay out. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/operations.py` and `btbs.operational_reviews` as revision `0038`, after `0037_certification_requirements`. Later phases add maintenance, health, comparison, promotion, rollback, and report rows on `ResearchTables`. The simulations page gains a read-only section. `app/paper/account.py` is not wrapped. `app/blockchain/` gains no signer.

## Mathematical and statistical methods

- Fee identity remains `gross_input_rao * fee_rate // 65535`. A missing rate stays unevaluated.
- Empty journal: `measure(())` leaves net P&L, drawdown, volatility, Sharpe, Sortino, fees, and turnover empty. `describe(())` returns 0 closed trades. Sharpe stays empty while `btbs.risk_free_per_period` is null.
- Drift needs at least 2 closed paper trades. Fewer than that is `INSUFFICIENT_DATA`.
- Regime and correlation gates stay 289 closed five-minute buckets and `max(30, ceil(0.8 * n_expected))` pairs. Both are unmet.
- No new estimator, CUSUM, or performance target is introduced.

## Governance and rollback

- Promotion requires a stored governance version, an unexpired approval, and `execution_enabled` false. None of those are available, so the request is `refused`.
- An approval does not carry to a new source digest. There is no digest to carry.
- `reactivate` continues to raise `approval`.
- Rollback requires an approved snapshot. With none stored, rollback is `unavailable` and restores nothing.
- A revoked or expired approval is not a rollback target. No such approval is stored.

## Operational reliability

- Existing alert thresholds stay: lag above 10 blocks, sample age above 90 seconds, and checkpoint age above 3 minutes.
- The observed analytics lag is 2,904 blocks. That is a stale-data finding, not a new objective.
- Recovery time and the five latency requirements stay `NOT_EVALUATED`.
- Incident deduplication stays the open name and evidence rule. The operations review does not call `collect`.

## Acceptance criteria

- Phase 02 stores one review, does not change a strategy, and returns the same row on a second call.
- Phase 03 stores renewal `FAIL` and does not turn an empty expiry into `PASS`.
- Phase 04 stores `INSUFFICIENT_DATA` with empty performance fields.
- Phase 05 stores the missing out-of-sample P&L and does not search the holdout.
- Phase 06 stores `not_compared` and posts no capital.
- Phase 07 stores `refused` and opens no account.
- Phase 08 stores `unavailable` and restores nothing.
- Phase 09 stores lag 2,904 and leaves latency `not measured`.
- Phase 10 shows those stored words and refuses POST.
- Phase 11 stores `not_sent`.
- Phase 12 passes the new tests and the Mission 16 decision test, then rolls back. Head is the new revision. The chain gap is unchanged. `execution_enabled` stays false.

## Sequence

02 review, 03 certification maintenance, 04 health, 05 research record, 06 comparison, 07 promotion refusal, 08 rollback refusal, 09 measurements, 10 page, 11 unsent report, 12 acceptance. Each phase starts only after the previous one is approved. Resuming job 109 is a separate data repair and is not folded into these phases.
