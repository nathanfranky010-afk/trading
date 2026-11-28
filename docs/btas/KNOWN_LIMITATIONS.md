# BTAS known limitations

Updated 2026-11-20 after the analytics pipeline was added.

- `btis_test` holds a 3-hour collect from 2026-11-20: 902 blocks, 9,547,568 to 9,548,469, all spec 492, with spot and fee on every pool row. Subnets were discovered once at the first block. A subnet registered later in the window has no lifecycle.
- Three kinds of stake event are quarantined because no documented rule covers them:
  - a zero-fee `StakeAdded` inside a stake move, transfer, or swap extrinsic;
  - a `StakeAdded` inside a neuron registration extrinsic whose fee does not match the pool rate;
  - a zero-fee `StakeRemoved` outside a move extrinsic.
- The collector refuses to start when its checkpoint is more than 30 blocks behind the head (`MAX_GAP`). After a pause, `btis_test` needs another reset before collecting again. The archive backfill job stores headers and pools, not full blocks.
- `tests/test_schema.py` downgrades `btis_test` to base. `tests/test_btss_schema.py`, `tests/test_btbs_schema.py`, and `tests/test_btas_contracts.py` downgrade part of the schema. A full suite run drops the research rows in those schemas. `tests/test_schema.py` also drops the `auth` schema, so accounts and tokens must be recreated afterward. Run those files only when the collected data can be lost. `tests/test_backfill.py::test_archive_resume_and_unsupported_pool` commits a netuid 1 lifecycle and cannot run while a discovered netuid 1 is open.
- `rewind_above` deletes `blockchain_events`, `extrinsics`, `subnet_pool_snapshots`, and `blocks` only. Rows in `subnet_metadata_history`, `subnet_snapshots`, `market_transactions`, and `whale_events` at those heights block the delete.
- Whale percentile and price-impact thresholds are not applied. Percentile needs a history sample. Price impact needs runtime quotes.
- Scores (`btas-score-pctrank-v1`), correlations (`btas-correlation-v2`), and regimes (`btas-regime-v2`) have passes. On `btis_test` they report `insufficient_history`: the 24h lookback needs 289 closed 5-minute buckets and 35 are stored. Hand recomputation of published rows against SQL (acceptance criterion 3) needs a continuous collect of at least 24 hours.
- Liquidity estimates have no pass, because the quote sizes are not approved. The score's liquidity factor is the TAO reserve only.
- Fundamentals in the score are chain emission only. A vendor source is not approved.
- Anomaly rows written before 2026-11-20 used a window that included the scored return. They keep that parameter set. New rows use the prior baseline.
- EMA, RSI, MACD, Bollinger, and ATR use `btas-indicators-v1` on 5-minute spot bars. A gap or a short warm-up stays NULL. RSI is NULL when average gain and average loss are both zero. They are not trading instructions.
- Anomalies need 31 consecutive 5-minute returns (30 prior plus the scored one), about 2.6 hours of contiguous blocks, with at least 10 non-zero prior returns.
- The production schema revision is `0001`. Production was not read or written in this work.
- Scores, when they exist later, are research priorities. They are not trading instructions.
