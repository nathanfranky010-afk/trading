# Liquidity model

Executable prices come from the chain’s quote, not from a local approximation stored as if it were the quote.

## What BTIS already states

`docs/MARKET_CALCULATIONS.md` defines:

- Display liquidity as the TAO reserve (`tao_in` on dynamic info).
- No user LP model. `UserLiquidityEnabled` is absent on spec 491, and the SDK marks `Swap.add_liquidity` and `toggle_user_liquidity` deprecated.
- Price impact `quote.tao_slippage / Q` using the runtime quote’s integer fields.
- The stored quote is the runtime simulation at the snapshot height.
- The constant-weight equation from `balancer.rs` is documentation and a drift check. It is not the stored quote.
- BTIS default sizes in that document are 1, 10, 100, and 1,000 TAO.

`MarketStateReader` already wraps the runtime quote calls. BTAS uses that reader. It does not add a quote RPC.

## What the mission asks

Research sizes named in the prompt are 0.1, 1, 5, and 10 TAO, or the equivalent Alpha for the other direction. Those sizes and the BTIS sizes disagree. Phase 01 does not pick a silent default. Implementation of quotes waits until one set is approved. Both can be configured later. Neither may be broadcast.

## Row contents

For an approved size, at one stored block and one `alpha_amm` lifecycle:

- Direction `tao_to_alpha` or `alpha_to_tao`
- Runtime output, fee, and slippage as integers
- Impact only when `Q` and `tao_slippage` were both returned
- Round-trip cost only when both directions returned
- Model version, block number, and quote time
- `stale` when the pool snapshot is older than the configured freshness bound

Modeled impact and the later difference between this quote and a real execution are different fields. This table stores the model. Realized deviation belongs on a trade row and is not invented for blocks that have no classified trade.

## Withheld markets

Root has no AMM quote in the BTIS market rules. A NULL reserve, a failed runtime quote, or an unsupported spec writes no numeric price. Thin markets are flagged when TAO reserve is below the configured bound. They are not given a zero impact.

## Current warehouse

Reserves exist for 199 blocks and 129 lifecycles. No quote column is filled. No liquidity row can be backfilled until a phase is approved to call the runtime.
