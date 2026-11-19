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

## Momentum and mean reversion

EMA length `N` is seeded with the arithmetic mean of the first `N` closes. After that, `EMA = (2/(N+1)) * P + (1 - 2/(N+1)) * previous EMA`. A series shorter than the slow length has no EMA. Equality of the fast and slow EMA is not an entry and not an exit.

Simple return over `k` closes is `P_t / P_(t-k) - 1`. Relative volume is the current volume divided by the mean of the previous `k` volumes. A zero current volume is not an entry. A zero baseline makes the ratio unavailable.

Mean-reversion z uses the previous `N` closes and excludes the current close. The standard deviation is the sample deviation, dividing the squared deviations by `N - 1`. No annualization is applied. A zero sample variance makes z unavailable. `z <= invalidate` is not an entry.

These series are constructed by the caller. The warehouse still has no spot closes, so the rules are not run on stored blocks.

## Capital flow and whale size

The flow factor for an interval is `user_net_tao_rao / opening_tao_reserve_rao`. The opening reserve is the first reserve in that interval. A later reserve is not the divisor. `user_net` remains buy `tao_net` minus sell `tao_gross`. A transfer, a failed fee identity, and a repeated event index are left out of that sum. If the stated net does not equal that sum, the rule blocks. Reserve growth with a zero trade net is not a buy.

Whale size uses the same opening reserve. A buy meets the size gate when its `tao_gross` is at least `opening_reserve * 0.01`. That fraction is the approved absolute-or-fraction detector's reserve fraction. Percentile and price impact are still not applied. Two addresses are not added together.

## Breakout and rotation

The breakout level is the maximum high of the previous `N` candles. The current candle is not in that maximum. Relative volume is the current volume divided by the mean of those same previous volumes. A zero baseline makes the ratio unavailable. A wick above the level with a close at or below it is not an entry. Spot candles and execution candles are not combined.

The rotation score is `relative_strength + flow_ratio - risk_penalty`. Volume must be positive. A candidate is rejected when `advantage_rao` is not greater than `entry_cost_rao + exit_cost_rao`. Those costs are supplied scenario assumptions. The score is not rescaled to 0–100. Ties break by lifecycle id. Each selected lifecycle and cash receive `1 / (selected_count + 1)`. An equal score does not replace a held lifecycle.

## Liquidity and relative value

Impact remains `quote.tao_slippage / Q`. The scenario return is `(sell_output_rao - buy_size_rao) / buy_size_rao`. The quote's `fee_rao` is already inside those outputs, so it is not added to the entry cost. A larger configured size is checked the same way. An empty size list stays empty.

The spread is `ln(P_A) - beta * ln(P_B)`. Beta is the ordinary-least-squares slope of the training logs only. A later price is not in that fit. The residual z uses the sample standard deviation of the earlier out-of-sample residuals, dividing by `N - 1`, with no annualization. The short weight is 0. This is not arbitrage. A sign change between the two halves of the training beta blocks the pair. A pair whose training Pearson correlation is below the configured minimum is broken.

## Regime labels

The filter does not turn prices into a regime. It reads labels that were already supplied. `uncertain` is read as `unknown`. On one block, the earlier of these names wins: `unknown`, `low_liquidity`, `high_volatility`, `bearish`, `range_bound`, `bullish`. A new label replaces the active label only after it appears on two consecutive blocks at or before `as_of`. A later block is ignored. A missing confidence stays NULL.

## Fusion

The research weights are price momentum 20, capital flow 25, whale behavior 20, volume 15, technical indicators 10, and liquidity 10. Each input is already on a 0–100 scale. This step does not rescale a raw measurement. The score is `sum(weight × factor) / sum(weights)` over the factors that are present. A missing required factor blocks. It is not replaced with zero. An optional factor that is absent drops out of both sums, and coverage is the kept weight divided by 100. A duplicated factor name blocks, so the same input is not added twice. A liquidity failure blocks before the score is used. The bands are `>= 80` strong buy, `>= 65` buy, `>= 40` hold, `>= 20` sell, and otherwise strong sell. The score is not a probability. Equal scores rank by lifecycle id.

## Specified by the mission

- simple return `P_t / P_(t-k) - 1`
- log return `ln(P_t / P_(t-k))`

`P` is TAO per Alpha from spot or from an execution series. The two series are not mixed. A NULL price makes the return NULL. Division by zero is unavailable, not infinity.

Quote-based net return is `(estimated TAO proceeds after exit costs - total entry TAO cost) / total entry TAO cost`. A fee or impact already inside the quote is not added again.

Reward/risk for a long scenario is `(target - entry) / (entry - stop)` only when `target > entry > stop`. Otherwise the ratio is NULL. It is not a guaranteed fill. The net ratio subtracts a supplied cost once: `(target - cost - entry) / (entry - stop)`, and only when `target - cost > entry > stop`. A missing cost leaves the net ratio NULL. A cost of zero leaves it equal to the gross ratio.

Volatility, when a later phase implements it, must name sample versus population standard deviation and any annualization. Phase 01 does not choose those.

Rolling anomaly thresholds use observations strictly before the bar being scored.

## Not available as numbers

Spot, fee, execution prices, TAO/USD, and quotes are unobserved on the warehouse. Moving-price bits stay out of `P`.
