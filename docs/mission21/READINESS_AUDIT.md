Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0080_regime_certifications`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

## Inventory

| System | Stored state | What a research campaign can use |
| --- | --- | --- |
| BTIS | 10,923 blocks, 9,541,914 through 9,558,473. One collection job, id 109, `paused` at cursor 9,543,714. One gap of 5,637 blocks after 9,543,713. | The stored blocks. The chain is not continuous. |
| BTAS | Candle checkpoint 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. Regime rows 0. Correlation rows 0. | Candles through the checkpoint. No regime feature is stored. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve strategy versions, every code hash `0`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. | The four coded rules. No validated strategy and no digest. |
| BTBS | Runs 80 and 82. Hypotheses, approvals, trials, folds, and research datasets are 0. `btbs.research_campaigns` does not exist. | The two completed runs. No accepted dataset and no campaign. |
| BTRS | 0 policies and 0 decisions. `r` and `d` are unset. | The fail-closed decision path. No stored approval. |
| BTPS | 0 accounts and 0 journal entries. | No isolated paper experiment. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run order. |

`btbs.governance_versions` is absent. Certification results are 0. Recomputing the Mission 16 decision stays `FAIL`. Mission 15 is the audit only.

Workers exist for live blocks, archive backfill, analytics, and strategies. Each of those takes an advisory lock. The paper worker does not. The parameter search in `app/backtesting/optimize.py` takes a caller-supplied budget and seals the holdout during selection. No stored campaign budget, timeout, memory quota, or concurrency limit exists. Choosing one now would be an invented limit.

## Missions 12–20

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Dataset rejection on a gap, four hypothesis templates, a sealed-holdout search, and walk-forward. `cross_subnet` stays false. | Datasets, hypotheses, trials, and folds are 0. |
| 13 | Cash books and allocation methods. Equal weight is the only method that can be `applied`. | No book is stored. |
| 14 | Journal drawdown and drift. Fewer than 2 closed trades is `INSUFFICIENT_DATA`. | The journal is empty. |
| 15 | The governance audit only. | `reactivate` raises `approval`. |
| 16 | Certification through `decide`. | The decision is `FAIL`. |
| 17 | Operational review and a refused promotion. | Those committed rows are empty. |
| 18 | Portfolio intelligence, all fail-closed when recomputed. | Those committed rows are empty. |
| 19 | Stress and tail risk, all fail-closed when recomputed. VaR stays empty. | Those committed rows are empty. |
| 20 | Regime research, all fail-closed when recomputed. The forecast stays `NOT_EVALUATED`. The comparison stays `not_compared`. | Those committed rows are empty. |

## Root causes

1. The research window from the first stored block through the analytics checkpoint includes the 5,637-block gap, so the Mission 12 dataset read rejects it. A campaign cannot be authorized on that window.
2. No governance table exists, so a campaign cannot receive the explicit authorization the specification requires. `reactivate` stays refused.
3. No compute, memory, storage, timeout, or experiment-count limit has been measured and approved. The search function will not run with an invented budget.
4. Hypothesis rows, trials, and folds are 0. The four strategy templates exist in code and are not bound, because binding requires an accepted dataset.
5. Code hashes are `0`. A reproduction claim cannot be verified by replay.
6. Regime rows and correlation rows are 0. Candidate robustness by regime and portfolio diversification have no stored inputs.
7. Job 109 is the archive reader for the gap. A destructive restart, checkpoint delete, or fault injection against it is outside this mission.
8. The Mission 16 decision remains `FAIL`. A research result cannot inherit trading authority.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0080_regime_certifications`. `execution_enabled` stays false. No signer is added. Production is not migrated. Job 109 is not restarted and not killed. No worker is started. `search` is not called. `open_account` is not called. No strategy becomes `VALIDATED`. No budget, timeout, memory quota, seed, or p-value is invented. Run 82 is not copied into a candidate score. BTRS is not bypassed.

Phase 02 records one campaign request at `m21-campaign-v1`. The state is `not_authorized`. The window 9,541,914 through 9,555,569 is rejected as `range_not_stored`, with a gap of 5,637 blocks. `btbs.governance_versions` is absent. No compute budget is stored. No campaign job is started. The fingerprint records that refusal. A second call returns the same row.

Phase 03 records hypotheses as `not_registered`. Stored hypothesis rows are 0. The four existing template names are listed and none are bound. No hypothesis is generated. A duplicate count is not treated as a trading approval. A second call returns the same row.

Phase 04 records the workflow as `not_scheduled`. No dependency job is inserted. Dataset construction, search, backtest, and walk-forward are not run. A second call returns the same row.

Phase 05 records resources as `not_budgeted`. Experiment count, concurrency, memory, storage, and timeout stay empty. Job 109’s cursor and status are unchanged. A retry cannot spend a budget that was not stored. A second call returns the same row.

Phase 06 records experiments as `not_run`. The existing backtest and search code is not invoked. Trials stay 0. Run 82 is not a new experiment result. No second backtest engine is added. A second call returns the same row.

Phase 07 records statistical evidence as `not_evaluated`. Accepted datasets are 0. The holdout is not searched. `cross_subnet` stays false. No significance claim is stored. A second call returns the same row.

Phase 08 records experiment intelligence as `not_prioritized`. No information-gain score is stored. The reading does not override the empty validation or the empty budget. A second call returns the same row.

Phase 09 records candidate evaluation as `ineligible`. Out-of-sample P&L, drawdown, costs, liquidity, turnover, and regime robustness stay empty. No confidence is invented. A second call returns the same row.

Phase 10 records the champion comparison as `not_compared`. Paper accounts are 0. No challenger is promoted and no account is opened. A second call returns the same row.

Phase 11 records reproducibility as `not_reproduced`. Every stored code hash is `0`. No replay is claimed. A second call returns the same row.

Phase 12 records promotion as `refused`. Governance is absent. `reactivate` raises `approval`. The Mission 16 decision stays `FAIL`. No strategy is activated and no approving risk decision is written. A second call returns the same row.

Phase 13 records recovery as `NOT_EVALUATED`. Job 109 stays paused at cursor 9,543,714. No worker is killed, no checkpoint is deleted, and no fault is injected. A second call returns the same row.

Phase 14 adds a read-only Research orchestration section on `/btbs`. An empty section says `No stored research campaign.` A stored section shows `not_authorized`, `not_registered`, `not_scheduled`, `not_budgeted`, `not_run`, `not_evaluated`, `not_prioritized`, `ineligible`, `not_compared`, `not_reproduced`, `refused`, and `NOT_EVALUATED`. POST stays 405. The research server is restarted only so that section can load.

Phase 15 runs the Mission 21 tests with the Mission 16 decision tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions are repinned to the final head. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/research_orchestration.py` and `btbs.research_campaigns` as the next revision after `0080_regime_certifications`. Later phases add hypothesis, workflow, resource, experiment, statistics, priority, candidate, comparison, reproduction, promotion, and recovery rows on `ResearchTables`. The simulations page gains a read-only section. `app/backtesting/optimize.py`, `app/backtesting/dataset.py`, and `app/workers/backfill.py` are not rewritten. `app/paper/account.py` is not wrapped.

## Statistical validation and leakage

Dataset acceptance stays the Mission 12 rule. A gap rejects the window. The search holdout seal stays in `optimize.py` and is not called. `cross_subnet` stays false. No multiple-testing correction is stored, so none is applied. No p-value, confidence level, or significance claim is written. A future block past the analytics checkpoint remains `beyond_checkpoint`.

## Resource scheduling

The existing advisory locks stay the process locks they already are. They are not a research budget. Phase 05 stores an empty budget. A duplicate call returns the same row and does not insert a second spend. No concurrency number, memory quota, or timeout is chosen. Job 109 is read and left paused.

## Reproducibility

A campaign fingerprint is the sha256 of the refusal: the rejected window, the gap, the absent authorization, and the empty budget. That fingerprint is not a replay of a completed experiment. Code hash `0` stays `unverifiable`. No git revision is invented for a run that did not execute.

## Governance

Research authorization and strategy activation stay separate. This plan grants neither. `decide` stays the Mission 16 rule. An adaptation or promotion call uses `reactivate` and requires the `approval` refusal. It does not call `promote` or `open_account`. A campaign row cannot set `execution_enabled` true and cannot write an `APPROVE` risk decision.

## Acceptance criteria for the proposed phases

- The campaign is `not_authorized`, the gap is 5,637, and the fingerprint repeats.
- Hypotheses stay unbound, the workflow stays unscheduled, and the budget stays empty.
- No trial is scored, the holdout stays unsearched, and no significance is stored.
- Candidates stay ineligible, the comparison stays unopened, and reproduction is not claimed.
- Promotion stays refused, strategy statuses stay `RESEARCH`, and the Mission 16 decision stays `FAIL`.
- Job 109 stays paused at cursor 9,543,714. The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405.

## Testing plan

Each phase has one rolled-back test on `btis_test`. Phase 15 runs the Mission 21 tests, the eleven Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out while job 109 holds the archive cursor. `tests/test_mission13_page.py` still raises `rejected dataset` and is not rewritten.

Mission 22 is not started.
