# Market calculations

Authoritative chain formulas stay in `docs/MARKET_CALCULATIONS.md`. BTSS does not define a second fee or a second trade classification.

## Already specified upstream

- Buy fee: `fee_paid = (tao_staked * 33) // 65535`. Net TAO is gross minus that fee. The documented sample is fee 2,008,953 on 3,989,600,000 rao.
- Sell fee is charged on Alpha. `alpha_gross = alpha_field + fee_paid`.
- A fee of 0 beside a stake-move event is a transfer, not volume.
- Impact: `quote.tao_slippage / Q`.
- VWAP for a bucket uses execution TAO over execution Alpha. It is NULL when Alpha is 0.
- SMA is the arithmetic mean of the last `length` finished closes. It is NULL when the window is short or contains NULL.
- User net flow is buy `tao_net` minus sell `tao_gross`. Reserve change minus that net is the protocol residual. Emissions are not trades.

## Specified here for later phases, not coded

The mission defines:

- simple return `P_t / P_(t-k) - 1`
- log return `ln(P_t / P_(t-k))`

`P` is TAO per Alpha from spot or from an execution series. The two series are not mixed. A NULL price makes the return NULL. Division by zero is unavailable, not infinity.

Quote-based net return is `(estimated TAO proceeds after exit costs - total entry TAO cost) / total entry TAO cost`. A fee or impact already inside the quote is not added again.

Reward/risk for a long scenario is `(target - entry) / (entry - stop)` only when `target > entry > stop`. Otherwise the ratio is NULL. It is not a guaranteed fill.

Volatility, when a later phase implements it, must name sample versus population standard deviation and any annualization. Phase 01 does not choose those.

Rolling anomaly thresholds use observations strictly before the bar being scored.

## Not available as numbers

Spot, fee, execution prices, TAO/USD, and quotes are unobserved on the warehouse. Moving-price bits stay out of `P`.
