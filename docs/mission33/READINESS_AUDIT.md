# Mission 33 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0228_simulation_assurance`. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No solver was called. No portfolio book was constructed. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused.

Mission 31 did not certify the dataset. Mission 32 did not certify an execution model. Twelve `RESEARCH` strategies and 1,536 `UNVALIDATED` signals are not an eligible book. An empty correlation table is not a covariance. A stored `price_impact` of 0 is not an execution cost.

## Inventory

| System | Stored state | What a later portfolio phase can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. One gap of 5,301 blocks after 9,544,049. Job 109 is paused at cursor 9,544,050. | The incomplete window. It is not a certified return history. |
| BTAS returns | Candles 90,112. Trading features 0. Technical indicators 0. `subnet_correlations` 0. `market_regimes` 0. | Candle rows without a stored correlation or regime. They are not a point-in-time covariance. |
| BTAS execution | Liquidity estimates 6: five `price_impact` values are 0 and one is NULL. Quarantined issues 2,459: fee identity 2,203 and missing price 256. | The same six quotes Mission 32 counted. A zero impact is not a portfolio cost. |
| BTSS | 12 strategies, all `RESEARCH`. 12 versions, every `code_hash` is `0`. 1,536 signals, all `UNVALIDATED`. | No validated strategy and no certified signal. |
| BTBS research | Research datasets 0. Hypotheses 0. Approvals 0. Strategy candidates 0. Portfolio versions, weights, allocation methods, and proposals 0. Validation folds 0. Runs 80 and 82 are `completed`, `execution_enabled` false, `result_is_performance` false. | The candidate and cash-book code. It has no accepted dataset to read. |
| BTBS portfolio intelligence | Portfolio datasets, covariances, capital efficiency, optimizations, liquidity, risk budgets, rebalances, stress, validations, experiments, and policy requests are all 0. | Fail-closed recorders. Their committed rows are 0. |
| Mission 31 | Data certifications 0. Data assurance rows 0. | The dataset is not certified. |
| Mission 32 | Simulation certifications 0. Simulation assurance rows 0. | The execution model is not certified. |
| BTRS / BTPS / BTES | Risk policies 0. Risk decisions 0. Paper accounts, orders, and fills 0. Execution orders were 0 at the Mission 32 acceptance and were not reopened. | No budget, no decision, and no virtual ledger. |

`app/analytics/correlation.py` can compute Pearson and Spearman from aligned returns and refuses a short sample. Nothing in the stored database called it. `MIN_CORRELATION_OBSERVATIONS` is 30. The covariance reason in `portfolio.py` stays `unavailable` when no correlation row reaches the checkpoint, when a stored correlation has fewer than 30 observations, or when the policy does not estimate a covariance.

## Verified prior missions

The recorders exist. Their committed research rows are 0 unless the inventory says otherwise. This audit did not recompute them.

| Mission | Verified in code | Portfolio meaning |
| --- | --- | --- |
| 12–13 | `candidates.record` selects a hypothesis only after an approved review on an accepted dataset. `portfolio.construct` puts unselected names in cash and keeps covariance `unavailable`. `allocation.evaluate` marks equal weight applied only when the stored book matches `shares`, and marks risk budget, volatility, mean variance, robust covariance, and liquidity constrained `unavailable`. A supplied risk-free rate is refused. | No dataset is accepted, so no book exists. Equal weight was not applied. |
| 14–16 | Quality, drift, and certification stay fail-closed. Latency stays `NOT_EVALUATED`. The 289-bucket phrase remains in the existing tests. | Research certification is not a portfolio certificate. |
| 17 | `rebalance.decide` stores `unchanged` only when a proposal is `REJECT` and the weights match the cash policy. `price_impact` on that decision stays NULL. | No proposal and no book are stored. |
| 18 | `portfolio_intelligence.py` stores covariance `unavailable` with shrinkage and condition number empty, efficiency `INSUFFICIENT_DATA`, six optimization methods `unavailable` with lambda empty, liquidity `not_applied`, and validation `not_scored` with `cross_subnet` false and `holdout_searched` false. | No solver and no covariance were stored. |
| 19–23 | Regime, orchestration, learning, and paper release stay fail-closed. Learning keeps `cross_subnet` false. | No regime label and no paper account are stored. |
| 24–30 | Agents, quality assurance, telemetry, recovery, security, performance, and release stay fail-closed. | None of them authorizes a portfolio. |
| 31 | `historical_integrity.py` leaves the dataset uncertified while the hole and the 2,459 quarantined issues remain. | A portfolio return cannot treat that history as certified. |
| 32 | `execution_simulation.py` leaves swap `NOT_EVALUATED`, impact `FAIL`, and assurance `not_authorized`. | A portfolio cost cannot treat the six quotes as a certified execution model. |

`app/backtesting/portfolio.py`, `allocation.py`, `portfolio_intelligence.py`, `rebalance.py`, `candidates.py`, and `analytics/correlation.py` stay as they are. Mission 33 must not overwrite them.

## What the current allocation path actually does

`construct` refuses a dataset that is not `accepted`. With no selected candidate it stores the whole capital as cash. Selected names share the basis points with cash, and the integer remainder stays in cash. The book checksum covers the candidate decisions, capital, checkpoint, and weights. `execution_enabled` is false. Research datasets are 0, so this function has no input. This audit did not call it and did not invent a capital amount.

`evaluate` refuses a risk-free rate. It refuses a book whose weights differ from `shares`. Mean variance and robust covariance copy the book's covariance reason. Liquidity constrained stays `unavailable` because no subnet weight is stored. Holdout scoring stays false. Allocation methods are 0.

`record_covariance` counts correlation rows at or before the candle checkpoint. Shrinkage and the condition number stay NULL. `record_optimization` writes the six method names as `unavailable` and stores lambda NULL. No solver is imported. `record_liquidity` counts null and zero impacts and does not use a stored zero as a cost. Those rows are not committed.

`correlation.py` returns NULL when a pair is shorter than the minimum. It does not fill a missing return with zero. Regime classification exists in that module. `market_regimes` is 0, so no label was stored. A later phase must not classify a regime from hindsight.

`app/risk/decision.py` returns `execution_enabled` false. No policy is stored, so no budget `r` or stop distance `d` exists. `app/paper/account.py` can open an account, and it still does not require a research approval. This audit did not call it.

The page already has `Portfolio` and `Portfolio intelligence`. Both are empty. A new section needs a different title.

## Missing portfolio capabilities

1. No portfolio contract binds an identity, a fingerprint, a capital unit, a weight rule, or an approval. Portfolio versions are 0.
2. No strategy is eligible. All 12 are `RESEARCH`, every code hash is `0`, every signal is `UNVALIDATED`, and candidates, datasets, and approvals are 0.
3. No dataset certificate and no execution-model certificate exist to attach to a candidate.
4. No point-in-time return series is stored. Features and indicators are 0. Correlations are 0. No covariance, shrinkage, or condition number is stored.
5. No capital budget is stored. Risk policies are 0. Lambda is empty. No feasible weight vector exists.
6. Liquidity-aware allocation has six quotes, five zero impacts, one null impact, and 2,203 quarantined fee identities. Mission 32 left that reading uncertified.
7. No subnet concentration, shared exposure, or drawdown limit is stored. BTRS has no decision to enforce.
8. No rebalance, turnover, or virtual ledger exists. Paper accounts are 0. Simultaneous signals have no book to compete inside.
9. Regime rows are 0. No regime-conditioned weight is stored.
10. No tail loss, stress loss, or correlated-loss scenario is stored. Validation folds are 0. The holdout was not searched.
11. No independent reviewer, expiry, or revocation is stored for a portfolio.
12. `/btbs` has no portfolio-construction section. The page ends at Execution simulation.

## Root causes

1. Dataset acceptance never ran. `construct` and `candidates.record` both refuse a missing accepted dataset, so the cash book and the candidate rows were never created.
2. Correlation and regime jobs did not store rows. The estimators exist, and the tables are empty.
3. Mission 18 left covariance and optimization unavailable on purpose. Lambda and shrinkage were not invented.
4. Mission 31 left history uncertified, and Mission 32 left execution uncertified. A portfolio certificate cannot upgrade either reading.
5. Strategies stayed `RESEARCH` and signals stayed `UNVALIDATED`. Selection by return was not implemented, and this audit does not add it.
6. Paper and risk tables were left empty. Opening an account or inserting a policy would create a ledger this mission has not approved.
7. The stored quotes do not cover a portfolio trade. A zero impact is not a cost input.

## Proposed architecture

New module `app/backtesting/portfolio_construction.py`. It records measurements. It does not call `construct`, `shares`, `candidates.record`, `allocation.evaluate`, `record_optimization`, `record_covariance`, `rebalance.decide`, `correlation.pearson`, `open_account`, or `evaluate`. It does not accept a dataset, choose a strategy, or write a weight.

Chain:

`record_construction_contract` → `record_candidate_eligibility` → `record_dependency_reading` → `record_capital_budget` → `record_liquidity_allocation` → `record_concentration_control` → `record_turnover_reading` → `record_regime_allocation` → `record_tail_reading` → `record_stability_reading` → `record_portfolio_certificate` → page → `record_allocation_stress` → `record_allocation_assurance`

Every row uses `execution_enabled` false and `result_is_performance` false. Evidence must not contain `://` or `CERTIFIED`. A blank operator raises `ConfigError`. A paper account or a `VALIDATED` strategy raises `ConfigError` containing `construction`. Duplicate `rule_version` returns the stored row. New tables use `ResearchTables`. Amounts stay integers. NULL stays NULL. No weight, lambda, covariance, shrinkage, or capital amount is stored.

The spec lifecycle words `DRAFT`, `VALIDATING`, `VERIFIED`, and `CERTIFIED` are not stored. `INELIGIBLE` and `INFEASIBLE` are stored in lowercase as the fail-closed readings below, because they name the measured state and are not approvals.

| Phase | Version | State | Table | Revision |
| --- | --- | --- | --- | --- |
| 02 | `m33-contract-v1` | `uncontracted` | `btbs.construction_contracts` | `0229_construction_contracts` |
| 03 | `m33-eligibility-v1` | `ineligible` | `btbs.construction_eligibility` | `0230_construction_eligibility` |
| 04 | `m33-dependency-v1` | `NOT_EVALUATED` | `btbs.construction_dependencies` | `0231_construction_dependencies` |
| 05 | `m33-budget-v1` | `infeasible` | `btbs.construction_budgets` | `0232_construction_budgets` |
| 06 | `m33-liquidity-v1` | `FAIL` | `btbs.construction_liquidity` | `0233_construction_liquidity` |
| 07 | `m33-concentration-v1` | `not_authorized` | `btbs.construction_concentration` | `0234_construction_concentration` |
| 08 | `m33-turnover-v1` | `not_authorized` | `btbs.construction_turnovers` | `0235_construction_turnovers` |
| 09 | `m33-regime-v1` | `NOT_EVALUATED` | `btbs.construction_regimes` | `0236_construction_regimes` |
| 10 | `m33-tail-v1` | `NOT_EVALUATED` | `btbs.construction_tails` | `0237_construction_tails` |
| 11 | `m33-stability-v1` | `NOT_EVALUATED` | `btbs.construction_stability` | `0238_construction_stability` |
| 12 | `m33-certification-v1` | `not_authorized` | `btbs.construction_certifications` | `0239_construction_certifications` |
| 13 | page | read-only | none | none |
| 14 | `m33-stress-v1` | `not_run` | `btbs.construction_stress` | `0240_construction_stress` |
| 15 | `m33-assurance-v1` | `not_authorized` | `btbs.construction_assurance` | `0241_construction_assurance` |

`0241_construction_assurance` revises `0240_construction_stress`. Each upgrade grants writer DML, reader SELECT, and writer sequence use. Downgrade refuses when rows exist.

Phase 02 stores scope `research database`. Portfolio identity, fingerprint, capital budget, and lambda stay empty.

Phase 03 stores 12 `RESEARCH` strategies, 0 `VALIDATED` strategies, 1,536 `UNVALIDATED` signals, 0 datasets, 0 candidates, 0 data certifications, and 0 simulation certifications. State stays `ineligible`. No strategy is activated.

Phase 04 stores correlation rows 0, feature rows 0, shrinkage NULL, and condition number NULL. State stays `NOT_EVALUATED`. Pearson is not called.

Phase 05 stores portfolio books 0, risk policies 0, and lambda NULL. State stays `infeasible`. No solver is called and no weight is written.

Phase 06 stores quote rows 6, zero impacts 5, null impacts 1, and fee-identity issues 2,203. State stays `FAIL` while nonzero impacts are 0. The quote rows are not rewritten.

Phase 07 stores risk policies 0 and risk decisions 0. State stays `not_authorized`. `evaluate` is not called.

Phase 08 stores paper accounts 0 and portfolio books 0. Turnover stays NULL. `open_account` and `decide` are not called.

Phase 09 stores regime rows 0. State stays `NOT_EVALUATED`. No label is written.

Phase 10 stores tail loss NULL and scenario rows 0. State stays `NOT_EVALUATED`. No shock is invented.

Phase 11 stores validation folds 0, `holdout_searched` false, and `cross_subnet` false. State stays `NOT_EVALUATED`. The 289-bucket phrase is not weakened.

Phase 12 runs only after eligibility is `ineligible`, dependency is `NOT_EVALUATED`, and liquidity is `FAIL`. Certified stays false. Reviewer count is 0. Expiry stays empty. Evidence says this reading does not certify a portfolio, and it must not contain `CERTIFIED`.

Phase 13 adds a read-only Portfolio construction section on `/btbs` after Execution simulation. The title is distinct from `Portfolio` and `Portfolio intelligence`. Empty text is `No stored portfolio construction.` The reader stops at the certification row. The section shows `uncontracted`, `ineligible`, `NOT_EVALUATED`, `infeasible`, `FAIL`, and `not_authorized`. It does not show `CERTIFIED`, `VERIFIED`, `VALIDATED`, `DRAFT`, `not_run`, or `m33-assurance`. POST `/btbs` stays 405. The existing empty texts `No stored portfolio.` and `No stored portfolio intelligence.` stay. The research server is restarted only so the new section can load.

Phase 14 calls `signing_offenders()` and stores `not_run`. No quote, weight, or strategy status is changed. A clear scan is not a portfolio stress test.

Phase 15 stores `not_authorized` through `record_allocation_assurance`. Certified stays false. `authorizes_live` stays false. `activates_portfolio` stays false. Scope is `research database`. Evidence says this reading does not certify a portfolio and does not authorize live trading. The page test runs before this migration exists.

## Eligibility

Eligibility counts stored strategies, signals, datasets, candidates, data certifications, and simulation certifications. A `RESEARCH` strategy is not selected. A signal is not moved to `VALIDATED`. An absent certificate stays absent.

## Dependency method

The dependency reading counts `subnet_correlations` and `trading_features`. It does not align candles, does not compute Pearson or Spearman, and does not fill a missing return. Shrinkage and the condition number stay NULL. The minimum of 30 observations remains the existing rule and is not applied to an empty table.

## Capital and optimization

The budget reading counts portfolio versions and risk policies. It stores lambda NULL. It does not choose a capital amount, a weight, or a solver. `infeasible` means no budget is stored. It is not an optimized book.

## Liquidity and execution

The liquidity reading repeats the Mission 32 counts: 6 quotes, 5 zero impacts, 1 null impact, and 2,203 fee-identity issues. It does not divide slippage by size and does not call `sim_swap`. State stays `FAIL`.

## BTRS and BTPS

Concentration counts policies and decisions and does not insert either. Turnover counts paper accounts and portfolio books and does not open an account or post a fill. Historical paper rows stay absent, so none are rewritten. `execution_enabled` on every new row is false.

## Walk-forward, stress, and sensitivity

Stability counts validation folds. The count is 0. `holdout_searched` and `cross_subnet` stay false. Tail loss stays NULL. The later stress phase is `not_run` and does not inject a shock. No sensitivity grid is stored.

## Independent certification

Certification requires the fail-closed eligibility, dependency, and liquidity readings, then stores `not_authorized`. Reviewer count stays 0. There is no researcher or agent signature. Assurance does not activate a portfolio and does not authorize live trading.

## Affected files

- `app/backtesting/portfolio_construction.py`
- `app/database/models/btbs.py`, appended after `SimulationAssurance`
- `migrations/versions/0229_construction_contracts.py` through `0241_construction_assurance.py`
- `app/api/btbs_read.py` and `app/api/btbs_page.py`
- `tests/test_mission33_*.py`
- `docs/mission33/` and `docs/PROGRESS.md`
- Alembic equality pins for Missions 13–33, excluding tests that still expect `0005_btbs_schema`

Not changed: `portfolio.py`, `allocation.py`, `portfolio_intelligence.py`, `rebalance.py`, `candidates.py`, `correlation.py`, `execution_simulation.py`, `historical_integrity.py`, paper, risk, collectors, and deployment units.

## Acceptance criteria

- Head on `btis_test` is `0241_construction_assurance` after the last test upgrades.
- The new construction tables are 0 after rollback.
- Research datasets, candidates, portfolio versions, correlations, regimes, paper accounts, risk policies, and `VALIDATED` strategies stay 0.
- Signals stay 1,536 `UNVALIDATED`. Strategies stay 12 `RESEARCH`.
- Liquidity estimates stay 6. Their impacts stay five zeros and one NULL.
- Quarantined issues stay 2,459. Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049.
- `execution_enabled` stays false on every new row. Evidence contains neither `://` nor `CERTIFIED`.
- The page section is `Portfolio construction`. Empty text is `No stored portfolio construction.` `No stored portfolio.` remains. POST `/btbs` stays 405.
- Acceptance runs the Mission 33 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, then rolls back.
- `tests/test_mission13_page.py` and the schema tests that expect `0005_btbs_schema` stay unchanged. `tests/test_service_recovery.py` is not run.
- No solver, no `construct`, no `open_account`, no `evaluate`, and no broadcast.

## Open questions

1. Equal-weight code can build a cash book only from an accepted dataset. This mission does not accept one and does not invent capital.
2. The 90,112 candles are not turned into a return matrix. Correlation rows stay 0.
3. Lambda, shrinkage, and a condition number stay empty. No numerical target is derived from an empty sample.
4. `open_account` remains ungated. This mission does not wrap it.
5. Mission 34 is not started.
