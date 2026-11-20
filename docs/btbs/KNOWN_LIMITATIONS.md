# Known limitations after the Phase 01 audit

- Production `btis` holds 208 finalized blocks, about 41 minutes on 2026-11-19, spec 491 only. The probed head is block 9,544,087, spec 492.
- The collection parser accepts specs 491 and 492. `SdkChainReader.connect` still rejects every other spec. Production live collection has not been started. The backtest execution model is still spec 491 only.
- Every stored pool row has NULL `spot_price_rao` and NULL `fee_rate`. Moving-price bits are present and are not spot.
- `market_transactions`, candles, capital flows, indicators, alpha prices, TAO/USD, features, anomalies, emissions, and wallet transactions have 0 rows.
- BTAS and BTSS tables are not on production. `btis_test` carries revisions through `0005_btbs_schema`. The warehouse rows above are on production only.
- Stake events are stored and unclassified. A fee-0 removal beside a transfer is not a trade. That rule is implemented in processing code and was not run on these events.
- `point_in_time` keeps a candle whose `block_number` is missing. That row is not a safe historical input.
- BTSS actions are research decisions. `execution_enabled` is false. `SELL` is not permission to short.
- `UnconfiguredExecutionModel` rejects every intent. Schema `btbs` can store a run and an empty fill. The ledger in `app/backtesting/accounting/ledger.py` is in memory. The GET API reads rows that were stored separately and does not write them.
- `preflight` accepts a complete fixture and rejects the stored warehouse in strict mode. The warehouse codes are `unclassified_stake`, `missing_spot`, and `missing_fee`. Permissive mode discloses those gaps and does not fill them.
- The spec 491 stake fee identity is checked in `app/backtesting/execution/spec491.py`. It does not compute alpha or TAO output from reserves. Spec 492 has no execution model.
- Phase 15 did not remeasure the warehouse. The coverage figures above are the Phase 01 and Phase 03 measurements. Genesis hash is still unread. `docs/PROGRESS.md` and `README.md` still describe an early BTIS phase.
