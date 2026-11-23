# Mission 12 acceptance

Recorded on 2026-11-22 from `btis_test`, revision `0023_research_approvals`. The acceptance run was 23 tests, all passed. No production migration. The collector was not started. `execution_enabled` stays false. No paper account and no dry-run order were left stored.

## Criteria

| Criterion | Result |
| --- | --- |
| A dataset names its bounds, checkpoint, and checksum, and a second build returns the same row | Met. The accepted window is 9,549,351–9,555,569. A later block is `beyond_checkpoint`. |
| A candle still open at the last block is excluded, and the holdout cannot be read during selection | Met. `HoldoutSealed` still refuses that read. |
| Training and test segments stay apart, and a label that reaches the test block is purged | Met. Block 9,555,569 stays outside every fold. |
| A search stops at its budget, repeats for the same seed, and scores only the training window | Met. The score is 6,192 bars after warm-up. It is not a return. |
| Fills and fees use the stored integer identity | Met on the existing fixture path. A comparison without a stored fee rate does not invent one. |
| Sharpe and Sortino stay empty while the risk-free rate is unset, and the reshuffle note stays with the sample | Met. The note says the reshuffle does not predict a later return. |
| Ready rules share one window, one capital, and one execution model | Met for `hold_tao`, `buy_and_hold`, and `momentum`. A different execution model is refused. Return differences stay empty. |
| The simulations page shows stored rows and leaves an empty run empty | Met. POST is refused. |
| Paper promotion requires a stored approval | Met. `momentum` is refused. `promote` writes no account and no dry-run order. |
| `execution_enabled` stays false, and the scanned packages do not sign or submit | Met. |

## What remains refused

`mean_reversion` stays blocked because no regime row is stored. `momentum` is not a paper candidate: no test P&L, no fee rate on the comparison, no approving risk decision, no stable fold pair, and no per-subnet result. The research tables were rolled back and are empty. The two stored `buy_and_hold` simulations remain. Live execution is not implemented.

Mission 13 is strategy selection and controlled paper experiments. It is not started, and it is not approval for a live transaction.
