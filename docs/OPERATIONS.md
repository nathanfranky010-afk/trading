# Operating the research processes

The default commands load configuration and return. They do not open the chain or the database.

```text
python -m app.workers.analytics
python -m app.workers.strategies
python -m app.workers.live
python -m app.workers.backfill
```

`--run` on the analytics and strategy commands opens `BTIS_DATABASE_URL` and commits.

- `python -m app.workers.analytics --run` reads `live_blocks` and stored chain rows. It writes `analytics_market_overviews` only when a closed window fits in the stored span, and `analytics_subnet_analysis` only when a subnet snapshot is stored. It then runs `app/analytics/pipeline.py` in this order: trades, then candles, flows, and whales, then anomalies. `live_blocks` is not moved.
- `python -m app.workers.strategies --run` evaluates the research rules against stored pools. It writes signals and the `btss_registry` checkpoint only when at least one signal is stored. Every stored signal has `execution_enabled` false and `validation_status` UNVALIDATED. A missing history or feature becomes `BLOCKED` or `NO_SIGNAL`. No signal is written when `live_blocks` is absent.

`python -m app.workers.live --collect` opens the chain and writes finalized blocks. `SdkChainReader.connect` accepts specs 491 and 492 and rejects every other spec. Point `BTIS_DATABASE_URL` at a database whose name ends in `_test` for a local run. Do not point it at production `btis`.

Subnet discovery is `read_subnet_observations` plus `apply_discovery` at a block that is already stored. Pool rows for that block are attached afterward with `attach_pools`. Both write only to the database named by `BTIS_DATABASE_URL`.

## Analytics pass

| Stream | Source | Written when |
| --- | --- | --- |
| `analytics_trades` | `StakeAdded` and `StakeRemoved` rows in `blockchain_events`, with the pool `fee_rate` at that block | Every block up to `live_blocks` was read. An event without an observed fee, a lifecycle, or a passing fee identity becomes a `data_quality_issues` row and no trade |
| `analytics_candles` | Pool `spot_price_rao` and stored trades | At least one bucket closed and every height in it, plus one block on each side, is stored |
| `analytics_flows` | Stored trades and pool reserves and emissions | Same bucket rule. A lifecycle with a quarantined stake event in the bucket gets a row with NULL amounts |
| `analytics_whales` | Stored trades, `Balances.Transfer`, `StakeAndHotkeyTransferred`, the `whales` thresholds | Every block up to the trades checkpoint was read |
| `analytics_anomalies` | 5-minute spot closes | `anomalies.min_points` consecutive 5-minute returns exist |

A module never runs past its upstream checkpoint. It stops before the first block whose spec is outside `SUPPORTED_SPECS`. Each module runs in a savepoint. A failure rolls back that module only and keeps its earlier checkpoint. Each run writes one `system_health` row per module, with `process` set to `btas:<stream>` and `last_error` holding `insufficient_history`, `unsupported_runtime`, or `processing_failed` plus the detail. A second run over the same blocks stores nothing new.

Scores, regimes, correlations, and liquidity have no pass. The dashboard shows `method_not_configured` for them until a method is approved.

Spot price is the integer `price` from `SwapRuntimeApi.current_alpha_price_all` at the block. Fee rate is `Swap.FeeRate`. The collector reads the storage map once per block. Netuids absent from the map take the storage default, read once per spec with a per-netuid query. Reading all 129 netuids one at a time took 52 seconds.

A dashboard response of 200 means an `analytics_%` checkpoint exists. Sections whose own stream was not written stay `coverage_gap`. That is not an analytical result. Spot and fee stay NULL when the stored pool did not observe them. One stored block does not close a 5-minute overview window, so `analytics_market_overviews` stays absent.
