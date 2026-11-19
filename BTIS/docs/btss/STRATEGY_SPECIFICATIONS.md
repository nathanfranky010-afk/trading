# Strategy specifications

These are the mission hypotheses. None are implemented. None are validated. Research defaults are configurable and unapproved as trading rules. Phase 01 does not simplify them.

Every strategy is blocked on the current warehouse because spot is NULL, candles are empty, and quotes are absent. The notes below say which additional input each one needs.

## Momentum

Hypothesis: relative strength that coincides with trading participation may continue. Inputs: closed candles, fast and slow EMA, a 24-bar return, relative volume above 1.5, positive net flow, and liquidity. Research defaults: EMA 12 and 26. Entry candidate when the fast EMA is above the slow EMA and the return, volume, and flow gates pass. Exit on trend reversal, weaker flow, or the holding horizon, with hysteresis. No signal before warm-up. EMA is not implemented in BTAS. The indicator module stores EMA as NULL.

## Mean reversion

Hypothesis: a temporary deviation may revert in a stable regime. `z = (P - rolling mean) / rolling standard deviation` on previous closed observations. Research defaults: 30 bars, entry at `z <= -2`, exit at `z >= -0.25`, invalidate at `z <= -3` or an adverse regime. Zero variance returns no z. A persistent downtrend is rejected by the regime gate. The regime label on the current code is `uncertain`, which blocks this strategy.

## Capital flow

Uses observed trade net flow, not reserve change. Example factor: net flow divided by the opening TAO reserve of the same interval. Confirmation across configured windows, such as 15 minutes and 1 hour. Emissions-only reserve growth is not a buy. Missing intervals block. The classifier `capital-flow-spec491-v1` exists and has not been applied to the 376 `StakeAdded` and 412 `StakeRemoved` events.

## Whale behavior

Uses successful trades, wallet net accumulation, concentration, size versus opening liquidity, and unique wallets. Failed extrinsics, duplicate events, and non-trade transfers do not count. Separate addresses are not treated as one owner. Intent is not inferred. Price or flow confirmation is required. Whale hits in BTAS cover absolute TAO and reserve fraction only. Percentile and price impact are not implemented, and no whale row is stored.

## Breakout

Prior N-bar high and low exclude the current bar. Research default: close above the prior 20-bar high, relative volume above 1.5, and positive trade flow. Spot candles and execution candles stay separate. Confirmation cannot use a later bar. No candles are stored.

## Rotation

Ranks eligible lifecycles by relative strength, normalized trade flow, volume, and cost. Research defaults: top 3, 4-hour evaluation, rank hysteresis, and a minimum score gap. Cash TAO is an allowed weight. A rotation that does not clear the cost hurdle is rejected. Ties break by lifecycle id. Inactive or reused identities are excluded. No score normalization exists, so no rank can be published.

## Liquidity

Compares executable quotes at configured sizes. Impact is `tao_slippage / Q` from the runtime quote. A missing, stale, or zero-reserve quote is `BLOCKED`. Fees inside the quote are not added again. Configured quote sizes are an empty list. The working tree has no chain reader to request quotes.

## Relative value

Spread example: `log(P_A) - beta * log(P_B)`, with beta fit on a training window only. Long-only rotation or cash. This is not risk-free arbitrage, because shorting is not available. Unstable beta, broken pairs, and a missing leg are explicit blocks. Spot is NULL, so beta cannot be fit.

## Regime filter

Labels: bullish, bearish, range-bound, high-volatility, low-liquidity, unknown. BTAS currently emits `uncertain` with evidence `none_configured`. Unknown blocks any strategy that requires a confirming regime. Numeric regime rules are not approved.

## Fusion

Research weights, not a probability: price momentum 20, capital flow 25, whale behavior 20, volume 15, technical indicators 10, liquidity 10. A liquidity failure is a veto, not a low score. Missing required factors block. Illustrative bands: at least 80 strong buy, 65 buy, 40 hold, 20 sell, otherwise strong sell. Sell maps to reducing a long. These bands are not implemented and are not validated.

## Machine learning

Not enabled. See `ML_MODEL_CARDS.md`.
