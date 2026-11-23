# Mission 10 Phase 02 lineage

Read-only queries on `btis_test` on 2026-11-22. No row was written. Production was not opened. `execution_enabled` stays false.

## BTIS

The stored window is contiguous. 9,123 blocks run from 9,549,351 through 9,558,473 with no missing block number, no duplicate hash, no null spec, and no spec outside {491, 492, 493}. Inside the window, block time never moves backward. Every block after the first has a parent hash, that parent is stored, and the parent is the previous block number.

`runtime_upgrades` still has 0 rows. Spec on the block row is the compatibility source. Every collection checkpoint points at a stored block whose spec is 493. `live_blocks` is 9,558,473. The other checkpoints are 9,555,569.

Subnet lifecycles: 129 rows, all open, none with a negative netuid. All 129 were registered before 9,549,351, so their registration block is outside this window.

## BTAS

The analytics checkpoints at 9,555,569 are stored blocks. They are 2,904 blocks behind `live_blocks`.

Pool snapshots continue through 9,558,473. 374,616 of those rows are after 9,555,569, so pool state is newer than the analytics watermark. Whale events stop at 9,555,559, and none are after the whale checkpoint. Market transactions stop at 9,555,569. The latest candle bucket and the latest flow bucket both start at 2026-11-21 09:10 America/New_York. The checkpoint block 9,555,569 is 09:17:36 on that date. The live head is 19:02:24.

Quotes: 6 rows on 3 blocks from 9,555,406 through 9,555,569. Every quote block is stored. Output and fee are present on all 6, and none is marked stale. Regimes, correlations, opportunity scores, and wallet balance snapshots are 0. There is no checkpoint for regimes, correlations, or scores.

## BTSS

1,536 signals sit on one block, 9,555,569, which is the strategy watermark. That block is stored and its spec is 493. None points at a missing block or a missing lifecycle. None has a netuid that differs from its lifecycle. None is past the checkpoint. All are `UNVALIDATED`, and every `expires_at` is null. That was measured in Phase 01 and was not rewritten.

## BTBS

Runs 80 and 82 are `completed`, strategy `buy_and_hold`, spec 493, `execution_enabled` false. Both run from block 9,555,400 through 9,555,569, and both endpoints are stored. Run 80 has no fill. Run 82 has 2 fills, both `runtime_quote`, and both quote blocks are stored.

## BTRS, BTPS, and BTES

Risk policies, risk decisions, paper accounts, paper entries, paper orders, dry-run orders, dry-run events, and dry-run calls are all 0. There is no orphan downstream row because there is no downstream row. A current stored signal cannot become one of those rows without a validation label and an expiry that the signal table does not have.

## What must not be filled in

A missing regime, correlation, score, balance, decision, paper fill, or dry-run order stays missing. The pool rows after 9,555,569 are chain state, not a strategy signal and not a risk approval. The empty downstream tables are the fail-closed result of the signal status, not a dropped join.
