# BTBS handoff

Not delivered. Phase 15 of this mission is the handoff. Phase 01 records the contract BTBS will need.

BTBS must call the same strategy functions with a simulated clock and a synthetic portfolio. It must not see rows after the clock. It must not send an order.

The package BTBS will need, once the later phases exist:

- versioned strategy config and code hash
- the snapshot types in `INTEGRATION_CONTRACTS.md`
- the signal schema, with `execution_enabled` false and `validation_status` `UNVALIDATED`
- the quote interface, which returns NULL when the runtime quote was not stored
- eligibility and invalidation rules
- baselines: hold TAO, eligible buy-and-hold, and simple momentum
- fixtures marked as constructed when they are not captured chain values

No output of BTSS is a profitability claim or a production approval. Portfolio accounting stays in BTBS.
