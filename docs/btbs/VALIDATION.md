# Validation

`preflight` in `app/backtesting/validation/preflight.py` grades a sample that the caller already loaded. It does not open the chain and it does not write the database.

Strict mode raises `PreflightFailure` when a mandatory field is missing. Permissive mode returns the same code on the report and sets that coverage cell to `withheld`. Neither mode writes zero into a null amount. An observed fee of 0 stays 0.

Corruption fails in both modes: duplicate or gapped blocks, a broken parent link, a header that is not finalized, a missing spec, a spec other than 491, a reversed or repeated timestamp, a reversed or duplicate event index, a negative amount, two reserves for the same lifecycle and block, a pool outside its lifecycle, an unstamped candle, a spot candle mixed with an execution candle, a trade on root, and two providers that disagree at one timestamp.

On 2026-11-19 a read-only sample of production `btis` passed the block-link checks and failed strict mode with `unclassified_stake`, `missing_spot`, and `missing_fee`.

`run_replay` orders events by block, extrinsic index, and event index. A bar becomes visible on its own step, after the events of that block. A feature with no `available_at`, or with `available_at` after the step, stays hidden. Cancelling and resuming from the checkpoint reproduces one uninterrupted pass. The seed is stored and is not used to reorder events.

No walk-forward split or holdout optimizer is implemented.
