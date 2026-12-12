# Strategy specifications

These are the mission hypotheses. The research rules through fusion are unvalidated. The machine-learning strategy is present and disabled. Research defaults are configurable and are not trading rules.

Every strategy is blocked on the current warehouse because spot is NULL, candles are empty, and quotes are absent. The notes below say which additional input each one needs.

## Momentum

Hypothesis: relative strength that coincides with trading participation may continue. Inputs: closed candles, fast and slow EMA, a 24-bar return, relative volume above 1.5, positive net flow, and liquidity. Research defaults: EMA 12 and 26. Entry candidate when the fast EMA is above the slow EMA and the return, volume, and flow gates pass. Exit on trend reversal, weaker flow, or the holding horizon, with hysteresis. No signal before warm-up. EMA is not implemented in BTAS. The indicator module stores EMA as NULL.

## Mean reversion

Hypothesis: a temporary deviation may revert in a stable regime. `z = (P - rolling mean) / rolling standard deviation` on previous closed observations. Research defaults: 30 bars, entry at `z <= -2`, exit at `z >= -0.25`, invalidate at `z <= -3` or an adverse regime. Zero variance returns no z. A persistent downtrend is rejected by the regime gate. The regime label on the current code is `uncertain`, which blocks this strategy.

## Capital flow

`app/strategy/capital_flow.py` uses observed trade net flow, not reserve change. The factor is net flow divided by the opening TAO reserve of the same interval. The default windows are 15 minutes and 1 hour, and both must show a higher positive net than the previous bucket. Emissions-only reserve growth is not a buy. A missing interval blocks. The stated net must equal the sum of the supplied buys and sells. The classifier `capital-flow-spec491-v1` still has not been applied to the stored `StakeAdded` and `StakeRemoved` events.

## Whale behavior

`app/strategy/whale.py` counts successful buys and sells. Failed events, a repeated event index, and non-trade transfers do not count. Separate addresses are not one owner. A single accumulating address is labeled `single_wallet`, which is not an intent claim. Entry needs repeated accumulation of at least two buys, size of at least 1 percent of the opening reserve, and a positive flow or a rising close. Percentile and price impact are not applied. No whale row is stored.

## Breakout

`app/strategy/breakout.py` compares the close with the maximum high of the previous 20 candles. The current candle is outside that window. Entry also needs relative volume above 1.5 and positive trade flow. A wick that does not close through the level is not an entry. A stale bar blocks. Spot and execution candles stay separate. The failed-breakout check uses the previous close and the high before that close. No candles are stored on the warehouse.

## Rotation

`app/strategy/rotation.py` ranks open Alpha lifecycles by `relative_strength + flow_ratio - risk_penalty`. Defaults are the top 3 names and a 4-hour interval. Cash receives the same share as each selected name, so one selection leaves half in cash. A candidate whose scenario advantage does not exceed entry cost plus exit cost is left out. An equal score does not replace a holding. Ties in a new ranking break by lifecycle id. Ended, reused, and inferred rows are left out. A missing ratio blocks the universe. The score is not a 0–100 normalization.

## Liquidity

`app/strategy/liquidity.py` compares executable quotes at the sizes in its config. That list stays empty until a caller sets it. Impact is `tao_slippage / Q`. The return is sell proceeds minus the TAO size, divided by that size. The fee field is not added again. A missing quote, a stale quote, a zero reserve, or an impact above the configured maximum is `BLOCKED`. Spot is not treated as a quote. The working tree has no chain reader, so these fixtures are constructed.

## Relative value

`app/strategy/relative_value.py` fits `ln(P_A) - beta * ln(P_B)` on the training window and applies that beta to later prices. The residual z uses the sample deviation of the earlier residuals. A long receives half the weight and cash receives half. The short weight is 0. A missing short blocks. A beta that changes sign inside the training window is unstable. A weak training correlation is a broken pair. Misaligned timestamps block. Spot on the warehouse is still NULL, so this rule was not fit on stored prices.

## Regime filter

`app/strategy/regime.py` reads supplied labels. It does not classify prices, so the BTAS label remains `uncertain` until a numeric rule is approved. `uncertain` is treated as `unknown`. Mean reversion requires `range_bound`, and momentum requires `bullish`. Any other strategy does not require confirmation. Unknown blocks a strategy that does require it. A label must appear twice, on blocks at or before `as_of`, before it replaces the previous label. Two labels on the same block keep the more restrictive one, with unknown first.

## Fusion

`app/strategy/fusion.py` scores already-scaled factors with weights 20, 25, 20, 15, 10, and 10. The score divides by the sum of the weights that are present. A missing required factor blocks and is not filled with zero. A liquidity failure blocks even when every factor is 100. The bands are 80, 65, 40, and 20. Sell reduces a long only. With no long, the sell bands return `NO_SIGNAL`. The score is not a probability and the rule is not validated.

## Machine learning

`app/strategy/ml.py` is present and disabled. The data gate in `ML_MODEL_CARDS.md` is still unmet, so the strategy returns `BLOCKED` and does not fit a model.

The separate [adaptive portfolio study](../research/adaptive-portfolio-v1.md) compares a regime-conditioned rule, momentum and cash on sealed archives. It is not part of the strategy publisher or paper worker.
