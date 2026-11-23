# Mission 19 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0057_portfolio_policy_requests`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left running. The research server on 127.0.0.1:8766 was left running.

## Inventory

| System | Stored state | What stress analysis can use |
| --- | --- | --- |
| BTIS | 10,923 blocks, 9,541,914 through 9,558,473. One gap of 5,637 blocks after 9,543,713. Job 109 is `paused` at cursor 9,543,714. | The stored blocks. The chain is not continuous. |
| BTAS | Analytics checkpoint 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. Regimes 0. Correlations 0. Six quotes. Five stored price-impact values are 0 and one is empty. | Candles and quotes through the checkpoint. No correlation matrix. |
| BTSS | Twelve strategies, all `RESEARCH`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. Code hashes are `0`. | The stored decisions. No validated strategy. |
| BTBS | Runs 80 and 82, nets 0 and −19,248,739 rao. Folds, datasets, portfolios, and stress rows are 0. | The two runs. No portfolio book and no stress scenario. |
| BTRS | 0 policies and 0 decisions. `r` and `d` are unset. | The fail-closed decision path. No stored approval. |
| BTPS | 0 accounts and 0 journal entries. | No equity path and no balance to protect. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run liquidation. |

`btbs.governance_versions` is absent. Mission 15 is the audit only. Mission 16’s recomputed decision is `FAIL`. Mission 18’s stress function stores `not_observed` with zero historical scenarios and zero synthetic scenarios, and that row is not left committed.

## Missions 12–18

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Datasets and walk-forward. A window with a block gap is rejected. `cross_subnet` stays false. | Datasets and folds are 0. |
| 13 | A cash book and six allocation methods. Equal weight is the only method that can be `applied`. Covariance is `unavailable`. Liquidity is `not_applied`. | No book is stored. |
| 14 | Drawdown, volatility, and drift from a paper journal. Fewer than 2 closed trades is `INSUFFICIENT_DATA`. | The journal is empty. |
| 15 | The governance audit only. | No approval table. `reactivate` raises `approval`. |
| 16 | Certification through `decide`. | Certification rows are empty. The decision is `FAIL`. |
| 17 | Operational review, failed renewal, and refused promotion. | Those committed rows are empty. |
| 18 | A rejected portfolio window, unavailable covariance, insufficient capital efficiency, six unavailable optimizers, unapplied liquidity, a refused risk budget, an unavailable rebalance, `not_observed` stress, unscored validation, an unopened experiment, and a refused policy. | Those committed rows are empty. Recomputing them stays fail-closed. |

## Root causes

1. The research chain still has one gap, so a stress dataset from the first stored block through the analytics checkpoint is rejected.
2. There is no portfolio book, no paper equity path, and no closed paper trade. VaR and Expected Shortfall need a loss sample. None is stored. Run 82 is one simulation loss, not a portfolio loss distribution.
3. Correlation rows are 0, so contagion and tail dependence cannot be estimated. Covariance stays `unavailable`.
4. The documented price impact is `quote.tao_slippage / Q`. Five stored impacts are 0. That 0 is not a liquidation cost, and the constant-weight closed form is not executed as a fill.
5. No confidence level, holding period, or loss-sign convention is stored. Choosing one and emitting a number would be an invented estimate.
6. Mission 15 was not built. A protective state cannot be activated, and `reactivate` stays refused. The existing lifecycle names are `CANDIDATE`, `PAPER_ACTIVE`, `WATCH`, `REDUCED`, `SUSPENDED`, and `RETIRED`. `NORMAL` and `PROTECT` are not stored states.
7. Job 109 is paused on the archive budget. Recovery time was not measured. A fault injection against that job would be a destructive test and is not part of this audit.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0057_portfolio_policy_requests`. `execution_enabled` stays false. No signer is added. Production is not migrated. Job 109 is not restarted and not killed. `open_account` is not called. No strategy becomes `VALIDATED`. Run 82 is not copied into a loss distribution. No confidence level, horizon, or scenario loss is invented. Missing losses stay empty. BTRS is not bypassed.

Phase 02 records one stress dataset request at `m19-dataset-v1`. The window from the stored minimum block through the analytics checkpoint is rejected because of the gap. No price, reserve, position, or return is filled. The fingerprint records the rejection. A second call returns the same row.

Phase 03 records VaR and Expected Shortfall as `NOT_EVALUATED`. The loss sample has 0 observations. Both estimates stay empty. The reading states that VaR is not a maximum loss. No confidence level is chosen in order to produce a number. A second call returns the same row.

Phase 04 records stress scenarios as `not_observed`. Historical scenarios and hypothetical scenarios are both 0. No TAO decline is invented. No hypothetical path is labeled as a chain event. A second call returns the same row.

Phase 05 records liquidity crisis capacity as `not_applied`. The six quote fees keep the fee identity. A stored impact of 0 is not a stressed exit cost. Capacity stays empty. No local balancer fill is executed.

Phase 06 records contagion as `unavailable`. Correlation rows are 0. No tail-dependence coefficient is stored. The reading does not call a correlation a cause.

Phase 07 records drawdown as `INSUFFICIENT_DATA`. `measure(())` leaves net P&L, drawdown, and volatility empty. There is no high-water mark. Run 82 is not a portfolio drawdown.

Phase 08 records protection as `not_transitioned`. No `WATCH` or `SUSPENDED` row is written, because there is no paper position and reactivation is refused. Exposure is not increased.

Phase 09 records the BTRS and BTPS link as `refused`. No `APPROVE` decision is written. No paper account is opened. `r` and `d` stay unset.

Phase 10 records model validation as `not_validated`. There is no stored VaR to check, and an estimate is not compared with itself. Sample coverage is not called a success.

Phase 11 records recovery as the stored archive pause. Job 109 stays `paused`. Recovery time stays `NOT_EVALUATED`. No worker is killed and no checkpoint is deleted.

Phase 12 adds a read-only Stress section on `/btbs`. An empty section says `No stored stress.` A stored section shows the rejected dataset, `NOT_EVALUATED`, `not_observed`, `not_applied`, `unavailable`, `INSUFFICIENT_DATA`, `not_transitioned`, `refused`, `not_validated`, and the unevaluated recovery. POST stays 405.

Phase 13 records risk-model promotion as `refused`. `btbs.governance_versions` is absent. A lower estimated loss is not a reason to activate a model. Reactivation stays refused.

Phase 14 runs the Mission 19 tests with the Mission 16 decision test and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/stress_intelligence.py` and `btbs.stress_datasets` as the next revision after `0057_portfolio_policy_requests`. Later phases add VaR, scenario, liquidity, contagion, drawdown, protection, integration, validation, recovery, and promotion rows on `ResearchTables`. The simulations page gains a read-only section. `app/risk/decision.py` is not weakened. `app/paper/account.py` is not wrapped. No new lifecycle name is added to the existing check constraint.

## Mathematical models and independent checks

- Dataset acceptance stays the Mission 12 rule. A gap rejects the window. Missing prices and returns are not filled.
- When a loss sample exists, the specified conventions are `VaR_α(L) = inf{ℓ : P(L ≤ ℓ) ≥ α}` and `ES_α(L) = (1 / (1 − α)) ∫[α,1] VaR_u(L) du`. This phase has no sample and no stored `α`, so both stay empty. VaR is not stored as a maximum loss.
- Drawdown, when an equity path exists, remains peak equity minus later equity. The empty path leaves it empty.
- Fee identity remains `gross_input_rao * fee_rate // 65535`.
- Documented price impact is `quote.tao_slippage / Q`. A stored 0 is not that quotient.
- Correlation stays the documented pair gates. They are unmet. No tail-dependence formula is added.
- An independent check requires a separate reference and a stored estimate. With no estimate, the validation state is `not_validated`.

## Risk constraints

- BTRS still rejects a buy that lacks a signal, a supported spec, an expiry, a size, a quote, or a configured `r` and `d`.
- Spot age stays 5 blocks. Correlation observations stay at least 30.
- `execution_enabled` stays false. Protection does not raise a ceiling. `reactivate` still raises `approval`.
- A missing loss sample, a missing quote, or a gapped window fails closed. It does not become a zero loss.

## Acceptance criteria

- Phase 02 stores one rejected dataset and no filled return.
- Phase 03 stores `NOT_EVALUATED` with empty VaR and Expected Shortfall.
- Phase 04 stores `not_observed` and does not label a hypothetical path as a chain event.
- Phase 05 stores `not_applied` and does not treat a stored impact of 0 as an exit cost.
- Phase 06 stores `unavailable` and no tail-dependence number.
- Phase 07 stores `INSUFFICIENT_DATA` with an empty drawdown.
- Phase 08 stores `not_transitioned` and writes no lifecycle row.
- Phase 09 stores `refused` and opens no account.
- Phase 10 stores `not_validated`.
- Phase 11 stores the paused archive job and leaves recovery time `NOT_EVALUATED`.
- Phase 12 shows those stored words and refuses POST.
- Phase 13 stores `refused` and activates no model.
- Phase 14 passes the new tests and the Mission 16 decision test, then rolls back. The chain gap is unchanged. `execution_enabled` stays false.

## Sequence

02 rejected dataset, 03 unevaluated tail risk, 04 unobserved scenarios, 05 unapplied liquidity, 06 unavailable contagion, 07 insufficient drawdown, 08 no protection transition, 09 refused integration, 10 unvalidated model, 11 unevaluated recovery, 12 page, 13 refused promotion, 14 acceptance. Each phase starts only after the previous one is approved. Resuming job 109 is a separate data repair and is not folded into these phases.
