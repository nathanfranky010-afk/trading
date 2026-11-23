# Mission 12 dataset

`build` in `app/backtesting/dataset.py` reads stored rows and writes one `btbs.research_datasets` row. The version is `m12-dataset-v1`. The chain is not called. `execution_enabled` is false.

The block ceiling is the lowest stored checkpoint among `analytics_candles`, `analytics_flows`, `analytics_trades`, and `analytics_liquidity`. On this database that block is 9,555,569. A request past it is stored as `beyond_checkpoint`. A request for `market_regimes` while that table has no row in the period is stored as `regimes_absent`. A gap, a missing end block, or a spec outside {491, 492, 493} is stored as a rejection. No missing candle, regime, or quote is filled in.

An accepted row records the source block times, the block hashes at the two ends, the gap, the spec counts, the lifecycles that overlap the period, pool nulls, closed candle and flow counts, quote bounds, and the regime count. A candle whose bucket ends after the last source block is counted as excluded and is left out of the closed count. The same inputs return the stored checksum and the same row.

The measured window is blocks 9,549,351–9,555,569. It has no gap, no null spot in that range, and 247 closed five-minute buckets. The regime count is 0.
