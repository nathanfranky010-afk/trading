# Architecture

`app/backtesting/` is the simulation boundary. It calls BTSS for an intent. It does not collect chain data, and it does not compute a swap output from reserves.

```text
run_replay
    │  finalized spec 491 event or bar
    ▼
point_in_time → strategy.evaluate → OrderIntent
    │  requested_size_rao stays None, execution_enabled stays false
    ▼
UnconfiguredExecutionModel.simulate → rejected, no quantity, no price

ObservedSwap → Spec491StakeModel.settle
    │  fee identity only; a missing output stays empty
    ▼
Ledger.post_buy / post_sell → reconcile
    │
    ▼
check_order reads the ledger and posts nothing
measure / compare / search / walk / resample / settle
    │
    ▼
schema btbs, read by GET /v1/backtests and /btbs
```

`run_replay` orders events by extrinsic index and then event index. The bar for a block is a later step. A missing block is a gap step. The clock does not pass an unstamped candle into the context. `point_in_time` still keeps an unstamped candle when one is already on the context.

`Spec491StakeModel` checks the spec 491 fee identity. Spec 492 has no model. `settle` spends one TAO balance across lifecycle windows. `walk` purges a training row whose label reaches the test. `search` seals the holdout. `resample` describes a seeded reshuffle of a supplied sample.

Schema `btbs` holds the run, manifest, strategy snapshot, order, fill, ledger, position, equity, metric, fold, trial, warning, and artifact tables. Models are `BtbsBase`, separate from `Base`. A run cannot set `execution_enabled` or `result_is_performance`. A parser may be marked supported only for spec 491. A fill of quality `not_observed` cannot store a quantity or a price.

The in-memory ledger does not write those tables. The API reads rows that were stored separately.
