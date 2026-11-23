# Mission 13 rebalance

`decide` in `app/backtesting/rebalance.py` compares the stored weights with the cash policy. The policy version is `m13-rebalance-v1`. A repeat returns the stored row. `execution_enabled` stays false.

The book is cash, 10,000 basis points. The drift is 0 basis points and no name enters or exits, so the turnover count is 0. The decision is `unchanged`. No trade row is written. `fee_rao` and `price_impact` stay empty. A missing observation is not stored as zero.

A trade still needs a stored quote. `require_quote` rejects lifecycle 0, block 9,555,569, and size 1 rao because no quote is stored for that key. No price impact is computed in its place.

`fee_identity` is `gross_input_rao * fee_rate // 65535`. It is not applied to the unchanged book, because there is no gross input. The decision is stored only after the rejected buy proposal. No paper fill and no dry-run order are written. The test rolled the row back. `btis_test` is revision `0028_rebalance_decisions`.
