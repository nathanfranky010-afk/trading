# BTES policy

`app/execution/policy.py` `evaluate` returns one in-memory intent, or a refusal with no intent. The result's `execution_enabled` is false. The function does not read the database, call the chain, sign, or submit.

The policy version is `btes-policy-v1`. The intent id is the SHA-256 of policy version, decision id, signal id, lifecycle, block, action, and permitted rao. The same inputs return the same id. A refusal has no id. `DRY_RUN_COMPLETE` is not set in this phase. A passing intent has status `VALIDATED`, which is the order state, not a strategy label.

Checks stop at the first failure.

A live-submit request, or a decision whose own `execution_enabled` is true, is `execution_disabled`. A BTRS `REJECT` is `rejected` and creates no intent. A missing decision id or any other verdict is `missing_decision`.

The signal id must be present. The spec must be 491, 492, or 493. The block must have been observed, and the signal block must equal it. The strategy watermark, the chain head, and the liquidity watermark must be present and at least the intent block. A missing expiry is `missing_expiry`. `evaluated_at` at or after expiry is `stale`. The action must be `BUY`, `SELL`, or `REDUCE`. The lifecycle and netuid must match the signal.

Permitted rao must be positive and no larger than the requested rao. The quote must be at that block, not stale, and in the matching direction (`tao_to_alpha` for a buy, `alpha_to_tao` for a sell or reduce). Its size must equal the permitted rao and its output must be positive. Slippage above the caller's stored limit is `slippage_limit`. A missing limit is `missing_slippage_limit`. No limit is read from configuration.

A buy requires a TAO reserve at least the permitted size. A sell or reduce requires held alpha at least the permitted size. The inclusion fee must be observed. A missing fee is not treated as zero. Free TAO must cover the permitted size plus that fee on a buy, and the fee alone on a sell or reduce. A missing free-TAO snapshot is `missing_balance`.

When both the quote fee and the fee rate are present, the fee must equal `permitted_rao * fee_rate // 65535`. When either one is absent, the fee stays withheld and the identity is not invented.

`tests/test_btes_policy.py` passed. The package source does not import `bittensor` and does not call `submit_`, `sign_`, or `sim_swap`. No table was created.

The unsigned record built from a passing intent is `docs/btes/UNSIGNED.md`. Its SCALE bytes stay empty.
