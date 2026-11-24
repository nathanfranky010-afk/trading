# Known limitations

## Warehouse simulations (runtime-quote-v1), 2026-11-20

- A fill uses the quote against the state after the decision block, so it stands for being first in the next block. Same-block competition is not modeled.
- REDUCE is rejected as `reduce_not_sized`. SELL closes the whole position. BUY spends exactly one approved quote size.
- Open positions close at the last decision point through a quoted SELL (`end_of_run`). If that quote is rejected, the position is valued at spot, with a `position_marked_at_spot` warning.
- Equity marks alpha at stored spot. USD values stay NULL because no TAO/USD rows are stored. Sharpe and Sortino stay NULL until `btbs.risk_free_per_period` is set. `annualized_return` stays NULL.
- Fees on a closed trade add the buy fee in TAO and the sell fee in alpha valued at spot at the sell block.
- Decision points come every `btbs.bar_interval` (5m). The strategy sees closed `spot_state` bars only, up to `btbs.history_bars` (64).
- On the current data only `buy_and_hold` and `hold_tao` act. Other strategies report `short_history` or a missing feature until longer history is stored.
- There is no lock between processes. `--retry` on a `running` run is for a process that has exited.
- Quote fetches take 2 to 26 seconds each, so a run with many orders is slow the first time it runs.

## Phase 01 audit

- Production `btis` holds 208 finalized blocks, about 41 minutes on 2026-11-19, spec 491 only. The probed head is block 9,544,087, spec 492.
- The collection parser accepts specs 491, 492, 493, and 494. `SdkChainReader.connect` stays open when the head spec has no profile. `btbs.backtest_runs` still rejects `supported_parser` for a spec outside 491, 492, and 493. Production live collection has not been started. Warehouse runs fill through `runtime-quote-v1` on specs 491 to 493. The fixture path keeps the spec 491 model.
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
