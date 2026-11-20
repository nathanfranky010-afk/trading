# BTAS known limitations

These limits are in force at the end of Phase 01.

- The warehouse span is 208 finalized blocks, 41 minutes and 24 seconds, on 2026-11-19. Windows longer than that span have no coverage.
- `spot_price_rao`, `fee_rate`, `gamma_price_bits`, and `quote_weight_bits` are NULL on every stored pool row. Reserves and `moving_price_bits` are present. Moving price is not spot.
- Classified trades, candles, flows, whales, features, anomalies, emissions, and TAO/USD rows were not produced for this span. The functions exist and were not applied here.
- `btis-analytics` does not run those functions yet.
- The one-hour soak exit test was not completed.
- Production schema revision is `0001`. Nullable historical headers need `0002`, which was not applied.
- Netuid reuse, archive gaps, and analytics-versus-ingestion load were not observed on this database.
- EMA, RSI, MACD, Bollinger, ATR, correlation parameters, regime rules, and score normalization have no approved formula.
- Quote sizes in the BTIS document and in the BTAS mission differ. Neither set was executed.
- There is no dashboard. External alerts are not approved.
- Scores, when they exist later, are research priorities. They are not trading instructions.
