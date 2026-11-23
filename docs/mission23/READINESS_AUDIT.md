# Mission 23 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0104_paper_release_securities`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

There is no learning module. A paper outcome, an attribution, a calibration, a cost model, a degradation claim, a research-feedback hypothesis, a lifecycle recommendation, and a champion–challenger comparison are absent. Empty measurements stay empty. Run 82 is a stored backtest. It is not a paper outcome.

## Inventory

| System | Stored state | What learning can use |
| --- | --- | --- |
| BTIS | 10,923 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,451, 493 = 9,064. One upgrade row, 491 to 492. No upgrade row reaches spec 493. Blocks 9,549,410–9,549,412 labeled 493: 3. Job 109 is `paused` at cursor 9,543,714. One gap of 5,637 blocks after 9,543,713. | The stored blocks. The chain is not continuous. |
| BTAS | Candle, flow, trade, and liquidity checkpoints are 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. Regime rows 0. Correlation rows 0. Opportunity scores 0. Six liquidity quotes: one null `price_impact`, five stored zeros. | Candles through the checkpoint. A stored zero is not a measured price impact. No regime feature is stored. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve versions, every code hash `0`. 1,536 signals, all `UNVALIDATED`, every `expires_at` empty, every `signal_score` empty, every `score_is_probability` false, none with execution enabled. 590 signal factors. Signal outcomes 0. Strategy performance rows 0. Strategy models 0. | Signal provenance for unvalidated signals. No probability and no outcome. |
| BTBS | Research campaigns, hypothesis registries, budgets, experiments, statistics, candidates, champions, promotions, recoveries, datasets, hypotheses, folds, trials, paper experiments, attributions, monitoring drift, monitoring lifecycles, champion comparisons, certification results, and paper-release rows are 0. Runs 80 and 82 are completed `buy_and_hold` backtests. Run 80 net is 0 rao. Run 82 net is −19,248,739 rao. `result_is_performance` stays false. | Two stored simulations. No accepted research dataset and no committed learning row. |
| BTRS | 0 policies and 0 decisions. `r` and `d` are unset. `risk_free_per_period` is null in `config/base.yaml`. | The fail-closed decision path. Sharpe stays uncomputed. |
| BTPS | 0 accounts, 0 journal entries, 0 fills, and 0 legs. `reconcile` rebuilds balances from legs and is not invoked, because the journal is empty. | No verified paper outcome. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run fill and no chain fill. |

`btbs.governance_versions` is absent. One `auth.users` row has role `admin`. Recomputing the Mission 16 decision stays `FAIL`. The Mission 22 release, when recomputed, stays `REJECTED`. systemd unit files exist under `deployment/systemd/` and are not installed. `open_account` is not gated by governance. `reactivate` raises `approval`. `bind` raises `rejected dataset` on a dataset that is not accepted.

## Missions 12–22

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Dataset rejection on a gap, a sealed holdout, and `cross_subnet` hardcoded false. | Research datasets, trials, and folds are 0. |
| 13 | Cash books and attribution of an empty paper experiment. `attribute` leaves performance fields empty when `measure(())` does. | Paper experiments and attributions are 0. |
| 14 | Monitoring. Drift can be stored only as `INSUFFICIENT_DATA` with fewer than two closed trades. `PAPER_ACTIVE` is allowed by a check and is not written. | Monitoring drift and lifecycles are 0. |
| 15 | The governance audit only. | `reactivate` raises `approval`. |
| 16 | Certification through `decide`. | The decision is `FAIL`. Certification rows are 0. |
| 17 | Operational review, a refused promotion, and a champion comparison that is not a replacement. | Those committed rows are empty. |
| 18–20 | Portfolio, stress, and regime readings, fail-closed when recomputed. Regime `classify` is `btas-regime-v2`. Its confidence stays null. | Those committed rows are empty. Regime rows are 0. |
| 21 | An unauthorized campaign, four unbound templates, an empty budget, and a refused promotion. Recovery is `NOT_EVALUATED`. | Those committed rows are empty. |
| 22 | A rejected release, ineligible evidence, refused approval, failed preflight, unopened shadow, refused canary, refused activation, unevaluated validation, untransitioned suspension, rejected lifecycle, unevaluated reliability, and a failed security reading. | Those committed rows are empty. |

## Root causes

1. Paper accounts, journal entries, fills, and legs are 0. There is no verified paper outcome to reconcile, attribute, or learn from.
2. Every signal is `UNVALIDATED`, every score is empty, and `score_is_probability` is false. A forecast probability and a calibration curve are not stored.
3. Signal outcomes, strategy performance rows, and strategy models are 0. Predicted-versus-observed pairs do not exist.
4. The research window includes the 5,637-block gap, so an accepted dataset does not exist. `bind` refuses the four templates. The holdout is not searched.
5. Every strategy code hash is `0`. A learned artifact cannot be tied to a replayable digest.
6. Regime rows and correlation rows are 0. Regime attribution, regime-conditional cost, and covariance learning have no stored sample.
7. Five of six quotes store `price_impact` 0, and one is null. A stored zero is not the documented quotient `quote.tao_slippage / Q`. Synthetic fills are absent, and real execution fills are absent.
8. `risk_free_per_period` is null, and `r` and `d` are unset. Risk-adjusted utility and an approved risk budget are not available.
9. `btbs.governance_versions` is absent. One admin exists. There is no second approver, so a material lifecycle change has no independent approval to record.
10. The Mission 16 decision is `FAIL`, and the Mission 22 release is `REJECTED`. Learning cannot inherit a pass or an active paper book.
11. Job 109 is the archive reader for the gap. A worker restart, a checkpoint delete, or a fault injection against it is outside this mission.
12. `open_account` can still be called by older promotion code when that code’s own checks pass. This mission does not call it and does not wrap it.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0104_paper_release_securities`. The module is `app/backtesting/learning.py`. `execution_enabled` stays false. No signer is added. Production is not migrated. systemd is not installed. Job 109 is not restarted and not killed. No worker is started. `open_account`, `promote`, `bind`, and `collect` are not called. No strategy becomes `VALIDATED`. No probability, horizon, p-value, confidence, holding period, virtual capital, exposure, Sharpe input, shrinkage, or threshold is invented. Run 82 is not copied and is not a paper result. BTRS, certification, and the Mission 22 release checks stay in control.

Phase 02 records one outcome reading at `m23-outcome-v1`. The state is `unreconciled`. Paper accounts, journal entries, fills, and legs are 0. Signals stay `UNVALIDATED`. Event time, observation time, and availability time stay empty, because no paper fill exists. The fingerprint records that refusal. A second call returns the same row.

Phase 03 records attribution at `m23-attribution-v1`. The state is `not_attributed`. Strategy, subnet, regime, allocation, cost, turnover, risk, drawdown, liquidity, and interaction components stay empty. Uncertainty stays empty. The journal stays 0. A second call returns the same row.

Phase 04 records the research-to-paper gap at `m23-gap-v1`. The state is `not_compared`. Run 82 remains the stored backtest and is not a paper observation. Uncertainty stays empty. The reading says paper results are absent, so execution quality is not claimed. A second call returns the same row.

Phase 05 records calibration at `m23-calibration-v1`. The state is `NOT_EVALUATED`. `score_is_probability` is false on every stored signal. Signal outcomes are 0. No probability, hit rate, or horizon is stored. A second call returns the same row.

Phase 06 records cost and liquidity learning at `m23-cost-v1`. The state is `not_calibrated`. The six quotes are cited as stored quotes. Null impact stays null. A stored zero is not learned price impact. No synthetic fill is calibrated into an execution-cost model. A second call returns the same row.

Phase 07 records degradation at `m23-degradation-v1`. The state is `NOT_EVALUATED`. Monitoring drift rows are 0. Closed paper trades are 0. No sequential-test statistic and no false-alarm rate are stored. The existing Mission 16 `FAIL` remains the safety reading. A second call returns the same row.

Phase 08 records research feedback at `m23-feedback-v1`. The state is `not_authorized`. Research campaigns are 0. The four template names stay unbound. No hypothesis is generated from a paper outcome. Budgets stay empty. A second call returns the same row.

Phase 09 records safeguards at `m23-safeguard-v1`. The state is `sealed`. `holdout_searched` stays false. `cross_subnet` stays false. Significance stays empty. The gapped window is not described as an untouched holdout. A paper period is absent, so it is not reused as validation evidence. A second call returns the same row.

Phase 10 records portfolio learning at `m23-portfolio-v1`. The state is `NOT_EVALUATED`. Correlation rows are 0. Covariance, diversification, concentration, turnover, tail loss, and risk-adjusted utility stay empty. Virtual capital stays empty. A second call returns the same row.

Phase 11 records lifecycle intelligence at `m23-lifecycle-v1`. The state is `not_recommended`. `RETAIN`, `WATCH`, `REVIEW`, `REDUCE`, `SUSPEND`, `RETIREMENT_REVIEW`, and `RETIRE` are not written. `reactivate` raises `approval`. BTRS decisions stay 0. A second call returns the same row.

Phase 12 records champion–challenger validation at `m23-challenger-v1`. The state is `not_compared`. No champion is frozen. No challenger is proposed. Comparable virtual capital is empty. No promotion is granted. A second call returns the same row.

Phase 13 adds a read-only Learning section on `/btbs`. An empty section says `No stored learning.` A stored section shows `unreconciled`, `not_attributed`, `not_compared`, `NOT_EVALUATED`, `not_calibrated`, `not_authorized`, `sealed`, and `not_recommended`. POST stays 405. The research server is restarted only so that section can load.

Phase 14 records governance at `m23-governance-v1`. The state is `FAIL`. The signing scan is the existing isolation scan. The Mission 16 decision stays `FAIL`. The Mission 22 release stays `REJECTED`. `btbs.governance_versions` stays absent. Evidence must not contain `://`. Learning does not authorize a release. A second call returns the same row.

Phase 15 runs the Mission 23 tests with the Mission 16 certification tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions in the Mission 13 through 23 tests are repinned to the final head. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/learning.py` and `btbs.learning_outcomes` as the next revision after `0104_paper_release_securities`. Later phases add attribution, gap, calibration, cost, degradation, feedback, safeguard, portfolio, lifecycle, challenger, and governance rows on `ResearchTables`. The simulations page gains a read-only section. `app/paper/account.py` is not wrapped. `app/backtesting/lifecycle.py`, `app/backtesting/hypotheses.py`, `app/backtesting/optimize.py`, and `app/analytics/correlation.py` are not rewritten.

## Point-in-time evidence

A learning outcome needs an event time, an observation time, and an availability time from a paper fill. Those times stay empty while fills are 0. A signal `as_of` remains the provenance of an unvalidated signal. It is not rewritten into a paper event time. Delayed and revised observations are not invented. The stored fingerprint is the sha256 of the unreconciled reading. It is not a replay of a fill that was not stored. `reconcile` stays available for a future journal. This plan does not call it, because the journal has no legs.

## Statistical safeguards

The holdout stays sealed. `cross_subnet` stays false. Significance, covariance, calibration error, and uncertainty stay null. `score_is_probability` stays false, so classification accuracy is not stored and is not treated as profitability. A stored `price_impact` of 0 is not a learned cost. `risk_free_per_period` stays null, so Sharpe is not computed. Optimization trials are 0, so no search count is recorded as a spend. The 5,637-block gap keeps the research window unaccepted. An absent paper period is not later described as untouched validation evidence.

## Research feedback and lifecycle governance

Feedback cites the four unbound templates and the empty campaign table. It does not call `bind` and does not authorize a campaign. Rejected hypotheses are preserved by leaving the Mission 21 and Mission 22 refusals in force. Lifecycle recommendations do not write `RETAIN`, `WATCH`, `REVIEW`, `REDUCE`, `SUSPEND`, `RETIREMENT_REVIEW`, or `RETIRE`. The monitoring lifecycle remains a separate table and is not given a new state. `reactivate` stays refused. Material lifecycle changes have no second approver in `auth.users`. This plan does not invent one. BTRS still has to approve any future order. Learning does not write an `APPROVE` decision and does not set `execution_enabled` true.

## Reliability

No learning worker is added. Job 109 is read only when a phase already depends on its paused cursor, and its cursor and status stay `9543714` and `paused`. No checkpoint is deleted. No fault is injected. A repeated call returns the stored row for that rule version. Certification results and release rows stay immutable per their existing rule versions. The research server is restarted only for the Phase 13 page section.

## Acceptance criteria for the proposed phases

- The outcome is `unreconciled`. Accounts, journal entries, fills, and legs stay 0.
- Attribution stays `not_attributed`. Gap analysis stays `not_compared`. Run 82 stays −19,248,739 rao and is not copied.
- Calibration and degradation stay `NOT_EVALUATED`. Cost learning stays `not_calibrated`. A stored zero price impact is not a learned cost.
- Feedback stays `not_authorized`. Safeguards stay `sealed`. Portfolio learning stays `NOT_EVALUATED`.
- The lifecycle stays `not_recommended`. The seven recommendation names are not written. Champion–challenger stays `not_compared`.
- Governance stays `FAIL`. The Mission 16 decision stays `FAIL`. The Mission 22 release stays `REJECTED`.
- Strategy statuses stay `RESEARCH`. No signal becomes `VALIDATED`. `execution_enabled` stays false.
- The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405. Job 109 stays paused at cursor 9,543,714.

## Testing plan

Each phase has one rolled-back test on `btis_test`. Phase 15 runs the Mission 23 tests, the Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out while job 109 holds the archive cursor. `tests/test_mission13_page.py` still uses the gapped window and is not rewritten.

Mission 24 is not started.
