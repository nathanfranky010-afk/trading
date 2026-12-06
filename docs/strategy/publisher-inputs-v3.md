# Strategy publisher inputs, btss-publish-v3

The strategies worker reads rows already stored at or before the pinned block. Strategy rules and thresholds are unchanged. `execution_enabled` stays false. There is no migration.

## Holdings

Signals do not name an account. The publisher attaches one book:

- `strategy_publisher.holdings_account` or `BTIS_PAPER_HOLDINGS_ACCOUNT`, when set
- otherwise the only `REALTIME_PAPER` account

Several real-time accounts and no name leave the portfolio unobserved. A snapshot with a null block, or a block after the pin, is ignored. No snapshot is not an empty book.

## What each strategy can use

| Strategy | Wired input | Still blocked when |
| --- | --- | --- |
| buy_and_hold | Observed holdings for the selected account | The book is unobserved |
| whale | `whale_events` large buy and large sell at or before the pin | The event has no block, or the amount is not whole rao |
| capital_flow | `market_transactions` alpha buy and sell inside the closed window | Those trades do not sum to the stored window net |
| fusion | Score components on the 0–100 scale at the latest block at or before the pin | A required factor is absent. `technical` is always absent |
| rotation | Open lifecycles, the last two closes as a return, flow ratio, and volume when those measurements exist | Entry cost, exit cost, advantage, or risk penalty is not stored |
| momentum | The latest contiguous close window of length `lookback` | The newest close is missing, or the contiguous run is shorter than `lookback` |
| regime | `target_strategy` is each name in its allowed map | The stored label is not in that map. `sideways` is not a regime-rule label, so the rule treats it as unknown while the map is off |
| mean_reversion | The same close window the rule already uses (`window + 1`), and the stored regime label | The label is not `range_bound` |
| relative_value | Nothing | No configured pair source exists, so every leg stays missing |

A missing factor, close, or cost stays missing. It is not stored as zero.

Breakout keeps the full candle series. Its rule reads `lookback + 1` candles, and one more when it checks a failed breakout. Trimming that series to `lookback` would change the rule.

## Regime labels

Analytics writes `uncertain`, `sideways`, `bearish`, and `bullish`. Mean reversion asks for `range_bound`. The publisher does not rewrite one into the other.

`strategy_publisher.regime_map_enabled` defaults to false. The stored map is `sideways: range_bound`. Set `BTIS_REGIME_MAP_ENABLED=true` when that rewrite should apply to `context.regime` and the regime history. The regime rule itself is unchanged.

## Deploy

Restart the strategies worker (`python -m app.workers.strategies --follow`). Collector, analytics, paper, and the research app keep running.
