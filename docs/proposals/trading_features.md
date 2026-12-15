# Wiring `trading_features`

`btis.trading_features` exists and is partitioned by `bucket_start`. Nothing in the workers inserts a row. `tests/test_features.py` is the only place that constructs a `TradingFeature`. This note is a proposal. It does not add a writer, a migration, or a backfill.

## Who should write it

`app/processing/features.py` already computes a point-in-time view (`feature_view`, version `features-spec491-v1`). `export_features` writes that view to CSV and Parquet. It does not insert the table.

The writer should be a new pass on the analytics worker, after a 5-minute spot candle is closed. For each open alpha lifecycle and that bucket it would:

1. Read stored closes at or before the candle's block, plus the execution alpha and TAO needed for VWAP.
2. Call `feature_view`. Leave `ema`, `rsi`, `macd`, the Bollinger fields, and `atr` NULL. Those formulas are still undefined in `UNDEFINED`.
3. Insert one `TradingFeature` row with `feature_version = features-spec491-v1`, `availability_basis = block_time`, and `execution_enabled` not involved. This table has no execution flag.
4. Skip the insert when the primary key is already present, so a restarted pass does not duplicate a bucket.

The strategy worker stays a reader. It should not be the writer: it already publishes signals, and feature rows are inputs, not decisions.

## Schema

The table is already migrated. The primary key is `(lifecycle_id, interval, bucket_start, as_of_block, feature_version)`. The columns group as:

- Price and returns: `open_rao`, `high_rao`, `low_rao`, `close_rao`, `simple_return`, `log_return`, `momentum`, `volatility`, `relative_performance`
- Volume: `buy_volume_rao`, `sell_volume_rao`, `total_volume_rao`, `buy_sell_ratio`, `relative_volume`, `volume_momentum`
- Reserves and quotes: `tao_reserve_rao`, `alpha_reserve_rao`, `reserve_growth`, `price_impact`, `slippage_rao`, `executable_buy_price_rao`, `executable_sell_price_rao`
- Flow: `net_flow_rao`, `flow_momentum`, `flow_acceleration`, `relative_strength`
- Indicators: `sma`, `ema`, `rsi`, `macd`, `bollinger_mid`, `bollinger_upper`, `bollinger_lower`, `atr`, `vwap`
- Whale counts: `whale_buy_count`, `whale_sell_count`, `whale_buy_rao`, `whale_sell_rao`, `whale_net_rao`, `concentration`
- Availability: `available_at`, `availability_basis`, `source_max_block`, `quality_flags`

The first pass should fill only what `feature_view` actually computes: close, simple return, SMA, VWAP, source block, and quality flags. The other columns stay NULL until a formula exists. Do not invent indicator math to fill them.

## Readers

These already read the table and currently see an empty relation:

- `GET /features` in `app/api/service.py`. It looks up one lifecycle, interval, feature version, and `as_of` block, and returns `close_rao`, `sma`, and `vwap`.
- `learning_report` in `app/strategy/learning.py`. It only checks whether any row exists (`trading_feature_observed`). The fit stays refused.
- Row counts in the backtesting reports: `app/backtesting/historical_integrity.py`, `execution_simulation.py`, `allocation_monitoring.py`, `service_reliability.py`, `portfolio_construction.py`, `performance_engineering.py`, `release_engineering.py`, `project_closure.py`, `platform_acceptance.py`, `operational_validation.py`, and `security_acceptance.py`. They count rows. They do not compute from the columns.

No reader should change in the first wiring. A filled table makes `/features` return the stored SMA and VWAP, and makes `trading_feature_observed` true. The learning fit stays closed.

## Backfill

A backfill walks stored 5-minute spot candles that are already closed, in `bucket_start` order, one UTC day at a time. Each day is its own transaction: build the rows, insert the missing primary keys, commit, then the next day. A failed day leaves the earlier days stored and can be run again.

The backfill uses the same `feature_view` function as the live pass, with `as_of_block` equal to the last block of that candle. It refuses a database whose name does not end in `_test`, and it never opens the database named `btis`. It does not sign or submit anything.

Run the live pass first on new candles. Run the backfill only after that pass has been watched on one day of new buckets. The backfill is not required for `/features` to start answering for new bars.

## Cost

The live write is one row per open lifecycle per closed 5-minute candle per feature version. That is about 12 rows per subnet per hour, not one row per block. The features API reads one primary key. The learning report reads one row. The backtesting reports count the table.

The expensive part is the history backfill, because it reads every stored close for every subnet. Chunking by day keeps each transaction to one day of buckets. Indicator columns that stay NULL do not add compute. Storage is the width of the existing row, mostly NULL, once per bucket.

No migration. `execution_enabled` on signals and orders stays false. Chain access stays read-only.
