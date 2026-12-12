# BTRS decision

`app/risk/decision.py` `evaluate` returns `APPROVE`, `REDUCE`, or `REJECT`. The result's `execution_enabled` is false. The function does not read the database, call the chain, or submit a transaction.

The decision id is the SHA-256 of policy version, signal id, lifecycle, block, action, and requested rao. For a persisted paper account it also includes the account id, not the balance or evaluation time. Two accounts decide independently; a retry on the same account keeps the original verdict.

For an opt-in [percentage-sized paper BUY](../btps/CAPITAL.md), the request is calculated from the account and is **not** part of its retry key. The target, permitted size, marks, caps and selected executable quote are recorded as evidence instead. The fixed-size checks below remain the contract for legacy policies.

Checks stop at the first failure: execution requested, unknown action, missing signal, spec outside {491, 492, 493}, signal block different from the decision block, missing or passed expiry, non-positive size, then the side checks.

A buy rejects when equity, cash, reserve, or the stored quote is missing, when the request is larger than cash or the TAO reserve, and when `r` or `d` is unset. With both set, the budget is `floor(equity_rao * r / d)` rao. A positive budget below the request reduces the size. The reduced size must equal the stored quote size. A reduction to zero rejects. A sell or reduce rejects without a spot, without a held quantity, or when the request exceeds the holding.

A buy also rejects when the spot block is more than 5 blocks before the decision or after it, when quote slippage is missing, when the regime label is not one of `bullish`, `bearish`, `sideways`, `high_volatility`, and `uncertain`, when the correlation coefficient is missing or has fewer than 30 observations, or when fewer than two decision returns are available for the sample standard deviation. That deviation is not annualized. Drawdown is `peak_equity_rao - equity_rao`. A halt applies only when `max_drawdown_rao` is set. A missing whale count is `whale_not_evaluated` and does not become zero. A stored count above zero is `whale_observed` and does not reject.

`tests/test_btrs_decision.py` and `tests/test_btbs_risk.py` passed. The backtest gate in `app/backtesting/risk.py` is unchanged.

## Stored decisions

Schema `btrs` on `btis_test` is revision `0011_btrs_schema`. Tables are `risk_policies`, `risk_decisions`, and `risk_violations`. `execution_enabled` is constrained false. Production database `btis` was not migrated.

`app/risk/store.py` `record` inserts the decision. The same decision id returns the stored row and does not reserve cash again. For standalone risk batches, an approved or reduced buy reserves its permitted rao for that policy version. The next buy uses the caller's cash snapshot minus those reservations. A sell does not add cash back. Account-scoped proposals instead use the available cash from their own ledger. A second policy with the same version and different caps raises `PolicyConflict` and writes nothing.

Revision `0358_risk_paper_account` records the account on new paper decisions. Older decision ids and ledger references are unchanged: an account can reuse an old verdict only if its own stored paper order references that decision.

`/btrs` is a GET page. An empty table says `No stored decisions.` A missing id is 404. There is no POST route. `tests/test_btrs_store.py` passed on `btis_test` and rolled the rows back.

## Paper replay

`app/risk/paper.py` `paper` loads one `btss.strategy_signals` row and the stored spec, spot, reserve, quote, regime, correlation, and whale count at that signal's block. Cash, equity, peak equity, and decision returns come from the caller. A field that is not stored stays missing. `paper_batch` decides in order, so an earlier approved buy reduces the cash left for the next one. Neither function signs or submits.

A stored buy with a null expiry is `missing_expiry`. An unknown id is `missing_signal`. `HOLD`, `NO_SIGNAL`, and `BLOCKED` are stored only as `REJECT`. Revision `0012_btrs_signal_actions` allows those actions on `btis_test`. `tests/test_btrs_paper.py` passed and rolled the rows back.

For a persisted paper account, the peak is the highest of its opening deposit, current marked equity, and known equity marks from its order snapshots at or before both the signal block and evaluation time. New snapshots retain the marks before and after the order; older snapshots contribute their known closing marks. An unpriced holding makes current equity unknown, not zero. This measures absolute account equity, not cash-flow-adjusted strategy returns. Reaching a configured drawdown cap refuses new buys; it does not force a sale or prevent a risk-reducing exit.
