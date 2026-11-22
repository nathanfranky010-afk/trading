# Mission 08 — Phase 01 audit

Read-only. No BTPS table was created, no signal was relabeled, and production database `btis` was not opened. `execution_enabled` stays false. No wallet key is stored and no transaction is signed.

Measured on `btis_test` at revision `0012_btrs_signal_actions` on 2026-11-22.

## Readiness

| System | What is present | What blocks paper trading |
| --- | --- | --- |
| BTIS | `live_blocks` checkpoint 9,558,473. Stored blocks are spec 492 (59) and spec 493 (9,064). | Analytics checkpoints are behind the live head. |
| BTAS | Candle, flow, and whale checkpoints are 9,555,569. Whale rows: 324. Quote rows: 6, on 3 blocks, both directions. | Regime, correlation, and score checkpoints are absent. Those tables have 0 rows. |
| BTSS | Checkpoint `btss_registry` is 9,555,569. Signals: 1,536, one `as_of_block`. | `VALIDATED` count is 0. `expires_at` is null on all 1,536. Actions: BUY 128, HOLD 128, NO_SIGNAL 359, BLOCKED 921. `execution_enabled` true count is 0. |
| BTBS | Runs 80 and 82, both `buy_and_hold`, `completed`, `execution_enabled` false. Run 80 stored-quotes-only with no fill. Run 82 used a runtime quote. | The ledger is in memory for one run. It is not a standing wallet. |
| BTRS | `app/risk/decision.py` policy `btrs-policy-v2`. `app/risk/paper.py` replays one stored signal into `record`. Schema `btrs` has `risk_policies`, `risk_decisions`, `risk_violations`. | Stored policies: 0. Stored decisions: 0. A buy without an approved `r` and stop distance is `risk_budget_not_configured`. A null expiry is `missing_expiry`. |

There is no schema `btps` and no `app/paper` package. The research navigation has Home, Analytics, Signals, Simulations, and Risk. It has no paper account page.

## Existing pieces BTPS can reuse

- `app/backtesting/accounting/ledger.py`. Amounts are integer rao. `post_buy` debits gross TAO, fee included, and credits alpha out. `post_sell` debits gross alpha and credits the runtime TAO output. A missing spot makes equity `None`. `reconcile` rebuilds balances from the legs. This ledger is not stored.
- `app/processing/trades.py` `execution_price_rao` and the fee identity `gross * fee_rate // 65535`. A fee mismatch keeps the runtime fee.
- BTBS fills. The worker calls read-only `sim_swap`. `app/backtesting` does not call `sim_swap`. `--stored-quotes-only` rejects `no_quote`. Specs `{491, 492, 493}`.
- `app/risk/decision.py` `evaluate` and `app/risk/store.py` `record`. The decision id is stable. A second buy sees cash minus earlier permitted buys. `execution_enabled` on every decision is false.
- `app/risk/paper.py`. It loads the stored signal, spec, spot, reserve, quote, regime, correlation, and whale count. It does not post a fill.
- Workers use `pg_try_advisory_lock` and a stream checkpoint. The research pages are GET-only behind sign-in.

`app/strategy/registry.py` raises if a strategy status is `VALIDATED`. `app/strategy/contracts.py` allows only `UNVALIDATED`. Publish writes `execution_enabled=false` and `expires_at` null. The chain submit path is not in the research or risk packages. `submit_encrypted` in the block decoder is a parsed extrinsic name, not a sender.

## Root causes

### 1. No virtual account

- **Symptom:** `paper` returns a decision and posts no legs. `btrs.risk_decisions` has 0 rows. Schema `btps` does not exist.
- **Root cause:** Mission 07 stopped at the risk decision. The BTBS ledger lives inside one run.
- **Proposal:** Phase 02 persists the existing ledger rules for one paper account. The initial TAO amount is an argument on that account. It is not a new default in `config/base.yaml`.
- **Risk:** A second cash hold on top of the BTRS reservation would reject a buy that the ledger can pay.

### 2. No signal is validated or timed

- **Symptom:** 0 signals are `VALIDATED`. 1,536 expiries are null. One block, 9,555,569, is the only `as_of_block`, and it is not a 5-minute decision point.
- **Root cause:** `publish` stores `UNVALIDATED` and does not set `expires_at`. The registry refuses to assign `VALIDATED`.
- **Proposal:** Phase 03 consumes a signal only through `paper` and `record`. An `UNVALIDATED` signal is rejected as `unvalidated`. BTPS does not write `VALIDATED`. A null expiry remains `missing_expiry`.
- **Risk:** Treating research signals as validated would bypass the registry gate.

### 3. Risk inputs are not stored

- **Symptom:** 0 policies, 0 decisions, 0 regimes, 0 correlations, 0 scores. `r` and `d` are unset. Analytics checkpoints are 9,555,569 while `live_blocks` is 9,558,473.
- **Root cause:** The 289-bucket scoring gate has not published regime, correlation, or score rows. No budget has been approved.
- **Proposal:** Phase 03 fails closed on those codes. It does not invent `r`, `d`, a regime label, or a correlation.
- **Risk:** A paper fill without a stored `APPROVE` or `REDUCE` would bypass BTRS.

### 4. A fill is a stored or runtime quote, not a new formula

- **Symptom:** Six quote rows. Run 82 is the only completed fill. Constant-product is documented and not the stored quote.
- **Root cause:** Quotes come from `sim_swap` integers. The backtest package is not allowed to call it.
- **Proposal:** Phase 04 posts a fill only from a stored quote or from the existing read-only worker quote. The execution block is the signal block. Later chain state is not used. Unsupported spec is `unsupported_spec`.
- **Risk:** Coding the mission illustration `A*x/(T+x)` would invent a price.

## Proposed architecture

BTPS is a consumer. A paper order is a stored signal id, a BTRS decision id, and ledger legs. The decision is recorded before any leg. `REJECT` posts no legs. `APPROVE` or `REDUCE` may post one fill at the permitted rao, using the quote whose size is that permitted rao. The account row is locked in the same transaction as the legs. `execution_enabled` is a check constraint false. No private key column.

Available TAO for the next decision is the ledger cash minus permitted buys that are not yet filled. The fill then consumes that reservation instead of reserving the same rao again.

## Affected files, after later approval

- New `app/paper/` for the account, the persisted ledger, and the worker. It imports `app/risk` and does not import `bittensor`.
- New `app/database/models/btps.py` and a migration after `0012_btrs_signal_actions`, applied to `btis_test` only.
- New research route `/btps`, using the existing sign-in and the empty-state pattern.
- Unchanged: `app/backtesting/risk.py`, `config/base.yaml` caps, signal validation, and the chain submit path.

## Math already in the repository

- Fee: `gross_input_rao * fee_rate // 65535`. The runtime fee is kept when the identity does not match.
- Buy execution price: TAO net of the fee over alpha out. Sell execution price: TAO out over gross alpha. Both are integer rao.
- Equity: `cash + alpha * spot // 1_000_000_000`. One missing spot withholds the equity.
- Realized TAO on a sell: runtime TAO out minus the removed cost basis. Cost is removed in proportion to alpha, in integer rao.
- Risk budget, only when `r` and `d` are supplied: `floor(equity_rao * r / d)`.
- Drawdown: `peak_equity_rao - equity_rao`. No fractional drawdown and no annualized volatility.

## Phases

1. Phase 02, after approval: one virtual account and the persisted ledger. No fills from signals.
2. Phase 03: signal replay through BTRS only. `UNVALIDATED`, missing expiry, and missing risk inputs reject. No fill on `REJECT`.
3. Phase 04: one quote-backed swap for an `APPROVE` or `REDUCE`. No new pool formula.
4. Phase 05: a checkpointed worker with pause and emergency stop. It does not send a transaction.
5. Phase 06: the `btps` tables on `btis_test`, unique order ids, ledger constraints.
6. Phase 07: a read-only page. Empty accounts say there is no paper account. Figures come from stored rows.
7. Phase 08: accounting, duplicate signal, risk expiry, quote, restart, and a test that the paper package cannot sign.

## Acceptance for later phases

- A second post of the same order id does not add legs.
- A buy larger than available TAO is rejected and the ledger is unchanged.
- A `REJECT` decision has no fill.
- A signal with null expiry does not fill.
- Spec outside `{491, 492, 493}` does not fill.
- A missing quote does not fill.
- `reconcile` matches the stored legs.
- Restart continues from the checkpoint and does not create a second order.
- The page labels every figure as simulated.
- `execution_enabled` is false on the account, the order, and the decision.

## Blockers

- No approved initial balance, `r`, or stop distance.
- No `VALIDATED` signal and no signal expiry.
- Regime, correlation, and score rows are empty.
- Analytics data stops at 9,555,569 while live blocks are at 9,558,473.
- Mission 09, real-money execution, is out of scope.
