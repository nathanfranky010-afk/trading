# BTSS requirements

BTSS produces versioned research intentions for TAO ↔ Alpha markets. It reads BTIS and BTAS. It does not collect chain data again, and it does not sign, broadcast, custody, use leverage, or short.

SELL means reduce an existing long Alpha position. With no position on the snapshot, SELL is an exit intention, not permission to short. Every strategy stays `UNVALIDATED` until a later mission validates it. Unit tests do not set `VALIDATED`.

## Upstream inputs a strategy may use

| Input | Source today | Usable on the warehouse |
| --- | --- | --- |
| Lifecycle identity | `subnet_lifecycles` | Yes. Netuid is not the durable id. None have ended, so reuse is not observed |
| TAO and Alpha reserves | `subnet_pool_snapshots` | Yes, for 199 blocks |
| Spot price `P` | `spot_price_rao` | No. NULL on all 25,671 pool rows. Moving-price bits are not spot |
| Execution price | classified `alpha_buy` / `alpha_sell` | No. `market_transactions` is empty |
| Closed candles | `market_candles` | No rows. The candle rules exist in `docs/MARKET_CALCULATIONS.md` and are not applied |
| Trade net flow | `capital_flows` | The classifier exists. The table is empty |
| Quotes and impact | runtime `sim_swap_*` | No chain reader in the working tree. `liquidity_estimates` is not on production |
| TAO/USD | `tao_price_history` | Empty. USD exposure stays NULL |
| Regime | `market_regimes` | Not on production. The only implemented label is `uncertain` because no numeric rule is configured |
| Factor scores | `opportunity_scores` | Identity only. Raw measurements are not normalized to 0–100 |

## Actions

`BUY`, `HOLD`, `REDUCE`, `SELL`, `NO_SIGNAL`, `BLOCKED`.

A blocked row may still carry the candidate action that was rejected. Consumers must require an eligible active status. `execution_enabled` stays false.

## Eligibility, before any strategy

An evaluation returns `BLOCKED` with an explicit reason when any required item is missing:

- lifecycle is not an open `alpha_amm`
- a required input is NULL
- history is shorter than the strategy lookback
- the snapshot is not finalized or is older than the configured freshness bound
- a reserve is missing or not positive
- the required executable quote is missing, stale, or past the impact or cost limit

NULL is not replaced with zero. `NO_SIGNAL`, `HOLD`, and `BLOCKED` stay distinct.

## Point in time

A decision at block `N` may read rows with `block_number <= N` and `available_at <=` the evaluation clock. A later insert must not change that decision. The BTAS handoff already enforces this for score exports. BTSS evaluations must take the same cutoff. The warehouse does not yet store `available_at` on pool snapshots, so a future adapter has to say whether availability is block time or ingest time. That choice is not made in Phase 01.
