# BTAS known limitations

Updated 2026-11-20 after the analytics pipeline was added.

- `btis_test` was reset on 2026-11-20 and holds a 30-minute collect: 152 blocks, 9,544,906 to 9,545,057, all spec 492, with spot and fee on every pool row. Subnets were discovered once at the first block. A subnet registered later in the window has no lifecycle.
- The collector refuses to start when its checkpoint is more than 30 blocks behind the head (`MAX_GAP`). After a pause, `btis_test` needs another reset before collecting again. The archive backfill job stores headers and pools, not full blocks.
- `tests/test_schema.py` downgrades `btis_test` to base. `tests/test_btss_schema.py`, `tests/test_btbs_schema.py`, and `tests/test_btas_contracts.py` downgrade part of the schema. A full suite run drops the research rows in those schemas. Run those files only when the collected data can be lost. `tests/test_backfill.py::test_archive_resume_and_unsupported_pool` commits a netuid 1 lifecycle and cannot run while a discovered netuid 1 is open.
- `rewind_above` deletes `blockchain_events`, `extrinsics`, `subnet_pool_snapshots`, and `blocks` only. Rows in `subnet_metadata_history`, `subnet_snapshots`, `market_transactions`, and `whale_events` at those heights block the delete.
- A zero-fee `StakeAdded` inside a stake-transfer extrinsic fails the fee identity and is quarantined. The documented transfer rule covers `StakeRemoved` only.
- Whale percentile and price-impact thresholds are not applied. Percentile needs a history sample. Price impact needs runtime quotes.
- Scores, regimes, correlations, and liquidity have no pass. Score normalization, the regime rule, `btas.correlation_min_observations`, and the quote sizes are not approved.
- EMA, RSI, MACD, Bollinger, and ATR have no approved formula.
- Anomalies need `anomalies.min_points` (30) consecutive 5-minute returns, about 2.5 hours of contiguous blocks.
- The production schema revision is `0001`. Production was not read or written in this work.
- Scores, when they exist later, are research priorities. They are not trading instructions.
