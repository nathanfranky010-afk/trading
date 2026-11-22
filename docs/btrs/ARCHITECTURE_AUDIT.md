# Mission 07 — Phase 01 audit

Phase 02 added the in-memory decision in `app/risk/decision.py`. No row was stored, no configuration was changed, and production database `btis` was not opened. `execution_enabled` stays false.

The research database is `btis_test`. The collector and strategy worker default is `btis`. Those URLs are different.

## What already exists

| Piece | Where | What it does |
| --- | --- | --- |
| Order gate | `app/backtesting/risk.py` `check_order` | Allows or rejects one buy. A sell only checks that the alpha sold is held. |
| Stop and take | `exit_trigger` in the same file | Returns `stop` or `take` from an executable price. The runner does not call it. |
| Policy values | `config/base.yaml` `btbs.risk` | Every cap is null. `enforce_reserve` is true. |
| Runner use | `app/backtesting/runner.py` around the buy fill | Calls `check_order` after a runtime quote fills a BUY. `REDUCE` is rejected earlier as `reduce_not_sized`. |
| Ledger mark | `app/backtesting/accounting/ledger.py` | Alpha marks at spot: `alpha * spot // 1e9`. One missing spot makes equity null. |
| Drawdown metric | `app/backtesting/metrics.py` `_drawdown` | Peak minus a later trough, in rao. Not the fractional drawdown in the mission. |
| Volatility metric | `_volatility` | Sample standard deviation of decision returns, divisor `n - 1`. Not annualized. Needs two returns. |
| Correlation math | `app/analytics/correlation.py` `aligned` | Pairs sharing a block at or before `as_of_block`. A missing side is dropped. Version `btas-correlation-v2`. Minimum floor 30. |
| Regime math | `app/analytics/correlation.py`, `config/base.yaml` `btas.regime` | Version `btas-regime-v2`. Lookback 24h, minimum coverage 0.9, 24 active returns. |
| Whale rows | `btis.whale_events` | 324 stored rows. They are not an input to `check_order`. |
| Quotes | `runtime-quote-v1` | Fee check `size * fee_rate // 65535`. Output is the runtime integer. |
| Signals | `btss.strategy_signals` | 1,536 rows, all at block 9,555,569, all `expires_at` null, none with `execution_enabled`. |
| Simulations | runs 80 and 82 | Research rows only. Both `execution_enabled` false. |

There is no `app/risk` package, no risk-decision table, and no risk page.

## Upstream readiness on `btis_test`

| Input | Stored now |
| --- | --- |
| `live_blocks` | 9,558,473 |
| Candles, flows, whales | checkpoint 9,555,569 |
| `btss_registry` | 9,555,569 |
| Regime rows | 0. No `analytics_regimes` checkpoint. |
| Correlation rows | 0. No `analytics_correlations` checkpoint. |
| Opportunity scores | 0. No score checkpoint. |
| Quotes | 6 rows, 3 blocks, both directions. The original four sizes are at block 9,555,569. |
| Closed 5-minute history | The candle checkpoint has not moved, so the earlier count of 247 priced buckets has not been extended. The 289-bucket gate is still unmet. |

## Issue table

### 1. A buy can pass while a sell is unchecked

- **Symptom:** `check_order` returns allowed for a sell once the alpha balance covers the size. Stops, drawdown, and concentration are not applied. `exit_trigger` is tested and never called by the runner.
- **Root cause:** `app/backtesting/risk.py` lines 46–50 return immediately on `sell`. `app/backtesting/runner.py` calls `check_order` only inside the BUY branch.
- **Proposed solution:** Keep this gate for backtests. A BTRS decision is a separate function that can REJECT a sell when the mark or the policy is missing. Do not change a completed run's stored orders.
- **Files:** `app/backtesting/risk.py`, `app/backtesting/runner.py`, proposed `app/risk/decision.py`.
- **Math:** None new. A sell of more alpha than the ledger holds is already `insufficient_alpha`.
- **Acceptance:** A sell with a missing spot is REJECT when the policy requires a mark. Existing `tests/test_btbs_risk.py` still passes.
- **Risk:** Tightening the runner's sell path would change later simulations. Phase 02 should not do that until the decision function is separate.

### 2. A missing buy size is treated as zero

- **Symptom:** `gross = order.gross_tao_rao or 0` lets a buy with no size pass the order-size cap.
- **Root cause:** `app/backtesting/risk.py` line 53. Confirmed.
- **Proposed solution:** In the new decision function, a missing requested size is REJECT `missing_size`. Leave `check_order` unchanged until a regression test covers it, so the backtest suite does not move under this audit.
- **Files:** proposed `app/risk/decision.py`. `app/backtesting/risk.py` only if the same fix is approved for the runner.
- **Math:** No substitution of zero.
- **Acceptance:** Requested size null, zero, or negative is REJECT. A size above cash is REJECT `insufficient_tao`.
- **Risk:** Changing line 53 now can fail an existing runner test that relied on the zero. Do it in the new function first.

### 3. The configured caps are unset

- **Symptom:** `btbs.risk` sets `max_order_tao`, `max_drawdown_tao`, `max_loss_tao`, `max_positions`, and `max_concentration_bps` to null. Only `enforce_reserve: true` is active. A buy larger than cash is still rejected by the ledger, and a buy larger than the TAO reserve is `insufficient_liquidity`.
- **Root cause:** `config/base.yaml` lines 86–92. The runner builds `RiskPolicy` from those nulls.
- **Proposed solution:** Do not invent caps. Phase 02 REJECTS with `risk_budget_not_configured` when a policy asks for `E * r / d` and `r` or `d` is absent. Reserve and cash checks stay.
- **Files:** `config/base.yaml` is not edited in Phase 02. Proposed `app/risk/policy.py`.
- **Math:** The mission formula `risk_budget_tao = E * r` and `unconstrained_position_tao = risk_budget_tao / d` is not approved for a numeric `r` or `d`. Units would be TAO and a fractional stop distance. A stop does not guarantee the loss.
- **Acceptance:** With `r` unset, no decision returns APPROVE for a sized buy. With a fixture `r` and `d` supplied by the test, the size is `floor(E * r / d)` in rao and then the minimum of cash, quote size, and reserve.
- **Risk:** Writing a default `r` into YAML would approve trades the audit did not authorize.

### 4. Drawdown, volatility, and correlation are research metrics, not gates

- **Symptom:** Run 82 stores a rao drawdown. Sharpe stays empty because `btbs.risk_free_per_period` is null. Correlation and regime tables are empty.
- **Root cause:** Metrics run after a simulation. `analytics_regimes` and `analytics_correlations` have no checkpoint, and the candle checkpoint is still 9,555,569, short of the 289-bucket gate.
- **Proposed solution:** Phase 03 may REJECT when a required regime or correlation row is missing. It must not classify a regime from a short window and must not annualize volatility. The fractional drawdown `(peak - equity) / peak` needs approval before it replaces or sits beside the rao drawdown.
- **Files:** `app/backtesting/metrics.py`, `app/analytics/correlation.py`, `config/base.yaml`.
- **Math:** Existing sample standard deviation, divisor `n - 1`, per decision, not annualized. Pearson uses aligned blocks at or before the decision. Minimum correlation observations are 30. A missing price is dropped, not filled with zero.
- **Acceptance:** A decision that requires regime or correlation input is REJECT `missing_regime` or `missing_correlation` on the current database. A test with a future close is rejected by the existing `aligned` block filter.
- **Risk:** Turning the empty tables into a silent pass would hide the coverage gap.

### 5. Signals have no validity window

- **Symptom:** All 1,536 signals share block 9,555,569. `expires_at` is null on every row. BTBS does not read them. Block 9,555,569 is not a 5-minute decision point.
- **Root cause:** `publish` stores one decision at the analytics checkpoint. The signal table allows a null expiry. Confirmed by the count above.
- **Proposed solution:** A BTRS request without a stored signal id is REJECT `missing_signal`. A stored signal is eligible only at its `as_of_block`. A null expiry is REJECT `missing_expiry` when the policy requires a window, rather than treating it as forever.
- **Files:** `app/strategy/publish.py`, `app/database/models/btss.py`, proposed `app/risk/decision.py`.
- **Math:** The signal id remains the existing hash. No new score.
- **Acceptance:** The same signal id and block produce the same decision. A later block does not inherit the action.
- **Risk:** Inventing expiries would mark research signals as timed without a stored rule.

### 6. No audit record and no reservation

- **Symptom:** A risk result is a boolean on a backtest order. Two callers can both see the same cash.
- **Root cause:** There is no risk-decision table. The ledger is in memory for one run. `run_key` idempotency covers backtest runs, not risk decisions.
- **Proposed solution:** Phase 02 keeps the decision in memory and returns an id derived from the inputs. Phase 04 adds schema `btrs` with `risk_policies`, `risk_decisions`, and `risk_violations`, unique on the idempotency key. A second request with the same key returns the stored decision. Concurrent approvals reserve cash inside one transaction. No migration in Phase 02.
- **Files:** proposed `alembic` revision and `app/database/models/btrs.py` in Phase 04. `app/api` page in Phase 04, behind the existing sign-in.
- **Math:** Permitted size is the minimum of the approved caps, in integer rao. A reduction to zero is REJECT, not APPROVE.
- **Acceptance:** Two identical requests return one id. Two different buys that together exceed cash cannot both APPROVE.
- **Risk:** A new schema on `btis` is out of scope. Revisions apply to `btis_test` only after approval.

### 7. Whale evidence is stored and unused

- **Symptom:** 324 `whale_events` rows exist. The whale strategy on the stored pass was `NO_SIGNAL` / `unconfirmed` because the publisher did not reconstruct trades.
- **Root cause:** `check_order` has no whale input. The strategy context's trade list is empty.
- **Proposed solution:** Phase 03 can REJECT or flag when a verified whale row is inside the policy window. No row means the whale check is `not_evaluated`, not a pass and not a zero score.
- **Files:** `app/analytics/pipeline.py`, `app/strategy/whale.py`.
- **Math:** Use the stored whale reason. Do not recompute a threshold.
- **Acceptance:** A fixture whale row at the decision block is visible on the decision. Zero whale rows do not become "no whale".
- **Risk:** Treating the strategy's `unconfirmed` as a whale limit would mix two gates.

## Decision contract proposed for Phase 02

`evaluate(request) -> Decision` in a new module. It does not import `bittensor` and does not submit a transaction.

Precedence: missing, stale, or unsupported input → REJECT; a hard limit → REJECT; a smaller positive size → REDUCE; every mandatory check passed → APPROVE. `execution_enabled` is false on the decision. The id is a hash of policy version, signal id, lifecycle, block, and requested rao.

Mandatory checks in Phase 02, using numbers already in the repository: positive integer size, cash, reserve when `enforce_reserve` is true, supported spec in `{491, 492, 493}`, and a stored quote when a fill is required. Risk-budget sizing stays REJECT until `r` and `d` are approved. No composite score and no weight vector in Phase 02.

## Phase plan

1. Phase 02, after approval: the in-memory decision, reason codes, cash and reserve limits, and tests. No YAML caps, no migration, no dashboard.
2. Phase 03: wire drawdown, volatility, correlation, liquidity, regime, and whale only where a stored row exists; missing required rows REJECT.
3. Phase 04: `btrs` tables on `btis_test`, idempotency, and a read-only page.
4. Phase 05: replay a stored BTSS signal through the decision and a paper-trading function that returns the decision and does not sign.

## Blockers

- No approved `r` or stop distance `d`.
- Regime, correlation, and score tables are empty.
- Signals have no expiry and exist at one block.
- Fractional drawdown and any risk-score weights are not approved.
- Paper trading and live execution are out of scope. `execution_enabled` stays false.
