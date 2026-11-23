# Mission 10 final report

Measured on `btis_test` through 2026-11-22. Schema head is `0017_btes_schema`. No production migration was applied. The collector was not started. `execution_enabled` stays false. Nothing was signed or broadcast.

`/readiness` is the current classification. A check says READY only from its own stored rows. A system says READY only when every one of its checks does. None of the seven systems is READY. Two checks are READY: block 9,558,473 is spec 493, and zero strategy signals have execution enabled.

## 1. Executive summary

Research data is stored and internally consistent through block 9,558,473, and the analytics and strategy watermarks stop at 9,555,569. Every stored signal is `UNVALIDATED` and has no expiry, so a real buy is refused by risk and by paper. Paper and dry-run code can complete one synthetic signal inside a transaction that rolls back. Live execution is not implemented.

## 2. Component readiness

| System | Page result | Stored evidence | Live execution |
| --- | --- | --- | --- |
| BTIS | blocked | Stored head 9,558,473, spec 493. That block is stored. The last live sample’s finalized height is 9,560,645, so the stored head is 2,172 blocks behind that sample. `runtime_upgrades` has 0 rows. | Not implemented. The chain adapter reads. |
| BTAS | blocked | Eight analytics checkpoints are 9,555,569, which is 2,904 blocks behind the stored head. Regimes, correlations, and scores have no checkpoint. 247 closed 5-minute buckets are stored where 289 are required. Quotes: 6. | Not implemented. |
| BTSS | blocked | Watermark 9,555,569. Signals 1,536, all `UNVALIDATED`, all with a null expiry, zero with execution enabled. | Not implemented. The registry refuses to assign `VALIDATED`. |
| BTBS | blocked | Latest completed run is 82, ending at 9,555,569. Zero runs have execution enabled. Run 80 completed with no fill. Run 82 completed with two runtime-quote fills. | Not implemented. The run constraint forces execution false. |
| BTRS | blocked | No stored decision. Policy `btrs-policy-v2` is implemented. A stored buy records `missing_expiry`. | Not implemented. Decision rows are constrained false. |
| BTPS | blocked | No paper account. The worker command accepts a database name ending in `_test`. | Not implemented. |
| BTES | blocked | No dry-run order. SCALE bytes are not a column. A hotkey that looks like key material is refused. | Not implemented. Resume does not clear a halt. |

Research readiness is the stored window, the checkpoints, and the signals above. Paper-trading readiness is the rolled-back fixture: a synthetic approved signal can fill and reach `DRY_RUN_COMPLETE`, and the stored buy cannot. Live-execution readiness is not implemented for every system.

## 3. Root causes

- Publish writes a null expiry, and the registry cannot write `VALIDATED`. Risk, paper, and dry-run then stop. That is intentional.
- Regime, correlation, and score jobs have no checkpoint. Their health rows record the 289-bucket requirement against 247 stored buckets.
- The collector is stopped, so the analytics and strategy watermarks remain 2,904 blocks behind `live_blocks`.
- `runtime_upgrades` is empty. Spec compatibility comes from `blocks.spec_version`.
- Wallet balance snapshots are 0. A live balance read is not the balance at the signal block.
- Captured metadata stores call-name hashes for `add_stake_limit` and `remove_stake_limit`. It does not store a SCALE layout.
- The production role sees schema `btis` only, 208 blocks, maximum 9,542,121. That view is smaller than `btis_test` and was not used as the research dataset.
- `tests/test_btss_schema.py` and `tests/test_btbs_schema.py` still expect revision `0005_btbs_schema`. They were not run.

## 4. Severity and impact

| Item | Severity | Impact |
| --- | --- | --- |
| Live execution treated as available | High | A user could mistake a research or paper row for a chain transaction. The pages say they are not. |
| Signals unvalidated, expiry null | High for paper and dry-run of stored signals | No stored buy can be approved. |
| Analytics and strategy 2,904 blocks behind the stored head | High for current research | Candles, flows, quotes, and signals stop at 9,555,569. |
| Regimes, correlations, scores absent | High for a buy that requires them | The buy policy has no stored input. |
| Production role sees a different block set | High if that role is used for research | Research pages use the research URL. |
| Schema tests expect revision `0005` | Medium | A run of those tests can try to move the test database backward. |
| No paper advisory lock, no dry-run worker, systemd units not installed | Medium | One paper process is not excluded by the lock the strategy worker uses. |
| Four `session.execute` selects | Low | The older scan matches them. Each one is a `select`. |

## 5. Proposed solutions

These stay proposals. They were not done in this mission.

1. Rewrite the two schema tests so they expect head `0017_btes_schema` before any full-suite run.
2. Resume collection only when that is approved, and let the analytics and strategy watermarks advance from their stored blocks.
3. Leave signal labels and expiries unchanged until a separate approval names the rule that may write them.
4. Keep regime, correlation, and score jobs on the 289-bucket requirement.
5. Add the paper advisory lock and a dry-run worker only in a later mission.
6. Replace the four `session.execute` selects with `session.scalars` when those files are next edited.

## 6. Affected files

Mission 10 added `app/api/readiness.py`, the `/readiness` route, the nav and home card, and these tests: `tests/test_mission10_e2e.py`, `tests/test_mission10_recovery.py`, `tests/test_mission10_isolation.py`, `tests/test_mission10_readiness.py`. Phase 03 added two assertions in `tests/test_btrs_decision.py` and `tests/test_btes_policy.py`. Notes are under `docs/mission10/`. No migration was added.

## 7. Database changes

`btis_test` was already at `0017_btes_schema` before this mission. Mission 10 wrote no migration and no durable row. The end-to-end and recovery fixtures rolled back. Production was not migrated. After those tests, paper accounts, dry-run orders, and risk decisions were empty.

## 8. Mathematical verification

No formula was added. Fee, execution price, spot mark, reserve residual, impact, budget, drawdown, volatility, Sharpe, z-score, and paper realization already had tests. The budget floor is checked at a half-rao boundary: equity 3, r = 1, d = 2 does not approve a size of 2. A free balance equal to the permitted size does not cover an inclusion fee of 1 rao. The related file run passed 34 tests and skipped 4. A missing input stays null. Scores are not probabilities. Constant-product reserves are not a fill.

## 9. Integration tests

`tests/test_mission10_e2e.py` passed. A stored buy is `missing_expiry` from risk and `unvalidated` from paper, with no buy posted. A fixture signal is approved, filled from its quote, and stored as one `DRY_RUN_COMPLETE` record. The risk, paper, and dry-run pages show those rows and refuse POST. After rollback the three tables are empty and the stored buy remains `UNVALIDATED`.

`tests/test_mission10_recovery.py` passed. Spec 494 posts no paper buy and is stored as a dry-run rejection. A nested crash removes the next order. A duplicate log raises `illegal_transition`. Halt blocks the following order.

`tests/test_service_recovery.py` passed 25 and skipped 6. The schema-preflight test needs `BTIS_TEST_DATABASE_URL` in the process environment. `systemd-analyze` is not installed, so the unit-verify test stays skipped. The schema tests that expect revision `0005` were not run.

`tests/test_mission10_readiness.py` passed. The page matches the stored checks and refuses POST.

## 10. Reliability measurements

`live_blocks` is 9,558,473 at 2026-11-21 19:02:24 America/New_York. Analytics checkpoints and the strategy watermark are 9,555,569 at 09:17:36. The block gap is 2,904. The stored block times are 9 hours, 44 minutes, and 48 seconds apart.

The latest live health sample, 2026-11-22 02:17:41, records finalized height 9,560,645, committed height 9,558,426, and a lag of 2,219 blocks. The checkpoint written at 02:18:00 is 9,558,473. The readiness page measures that checkpoint against the sample’s finalized height: 2,172 blocks.

All 1,536 strategy runs share one evaluation time, 16 hours, 39 minutes, and 46.288389 seconds after the block time of 9,555,569. A run stores that timestamp and no start time. Risk, paper, and dry-run rows have no stored duration. One count of the 9,123 blocks returned in 0.001328 seconds on that connection. CPU is empty on 141 of 142 health samples. One strategies sample stores 83,267,584 bytes of RSS. No service objective is set.

## 11. Security findings

`app/blockchain`, `app/paper`, `app/risk`, and `app/execution` contain no signing or submission call in the Phase 07 scan. The only `import bittensor` statement is in `app/blockchain/sdk.py`. The only `sim_swap` names among those packages are the two read calls in `app/blockchain/market.py`.

`research_database_url()` reads `BTIS_RESEARCH_DATABASE_URL`, then `BTIS_TEST_DATABASE_URL`. A process that supplies only `BTIS_DATABASE_URL` raises `ConfigError`. When both URLs are present, the research function returns the test URL. Sign-in stays on for the research server. An unsigned visit to `/readiness` returns to the sign-in page.

The older whole-application scan still matches four `select` calls that use `session.execute`, in the backtest runner, the signals reader, strategy publish, and the dashboard. They were left as they are.

## 12. Remaining risks

- A stored signal still cannot complete paper or dry-run.
- The stored head is behind the last observed finalized height, and the analytics watermark is behind the stored head.
- The production role’s 208 blocks are a different view. Using that role for research would read the wrong set.
- Running the stale schema tests can fight revision `0017_btes_schema`.
- Paper has no advisory lock. Dry-run has no long-running worker. The systemd units under `deployment/systemd/` are not installed.
- SCALE bytes remain empty. Historical wallet balances are not stored.

## 13. Acceptance criteria

| Criterion | Result |
| --- | --- |
| Seven systems have an evidence-based class | Met. The page blocks all seven. Two checks are READY from stored rows. |
| Lineage across boundaries | Met. `docs/mission10/LINEAGE.md`. The stored window is contiguous. Downstream decision, paper, and dry-run tables are empty. |
| Mathematical reference tests | Met for the formulas that were checked. 34 passed, 4 skipped. |
| End-to-end integration | Met inside a rolled-back fixture. The stored buy is refused. |
| Restart and failure recovery | Met for the cases that were run. 25 service-recovery tests passed, 6 skipped. |
| Duplicate processing | Met. A second dry-run log that reuses sequence 1 is refused. |
| Unsupported runtime fails closed | Met. Spec 494 posts no buy and stores a rejection. |
| Performance measurements | Met as measurements. No objective was set. |
| No live signing or broadcasting | Met for the scanned packages. |
| Readiness page matches stored status | Met. |
| Unresolved risks documented | Met by this report. |

## 14. Recommended next priorities

Mission 11 is continuous monitoring, operational hardening, and paper-trading validation. It is not authorization for live execution. The first safety item inside the test suite, ahead of a full run, is the schema tests that still expect revision `0005`. Collection, signal labels, expiries, and any paper or dry-run worker remain separate approvals.

## 15. Deployment and execution restrictions

Research, paper, and live stay separate. Paper and dry-run pages state that they are not a blockchain transaction. `execution_enabled` remains false. Signing and broadcasting stay unreachable from the research, paper, risk, and dry-run paths. Production stays unmigrated. systemd units stay uninstalled. The collector stays stopped until a later approval starts it. Mission 11 does not approve a live transaction.
