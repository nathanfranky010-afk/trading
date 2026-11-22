# BTBS handoff

Operational state on 2026-11-22 is in `docs/btss/OPERATIONAL_READINESS.md`. The test database has a `btss_registry` watermark at block 9,555,569 and 1,536 unvalidated signals. Blocks collected after that watermark were not evaluated. `execution_enabled` is false.

`app/strategy/replay.py` is the adapter. BTBS calls `point_in_time` and `replay`, which call the same `evaluate` function. Rows with a block after `as_of_block` are removed first. A candle without a block stays visible. The replayed signal stays `UNVALIDATED` and `execution_enabled` is false.

`app/strategy/baselines.py` provides hold TAO and eligible buy-and-hold. Simple momentum is `app/strategy/momentum.py`. `app/strategy/handoff.py` writes `manifest.json`. The statement is "Not a profitability claim. Not a production approval. Portfolio accounting stays in BTBS."

BTBS must pass a simulated clock and a synthetic portfolio. It must not see rows after the clock. It must not send an order.

BTBS imports these pieces:

- versioned strategy config and code hash
- the snapshot types in `INTEGRATION_CONTRACTS.md`
- the signal schema, with `execution_enabled` false and `validation_status` `UNVALIDATED`
- the quote interface, which returns NULL when the runtime quote was not stored
- eligibility and invalidation rules
- baselines: hold TAO, eligible buy-and-hold, and simple momentum
- fixtures marked as constructed when they are not captured chain values

No output of BTSS is a profitability claim or a production approval. Portfolio accounting stays in BTBS.
