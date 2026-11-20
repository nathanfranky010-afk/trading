# Walk-forward

`walk` in `app/backtesting/walk.py` builds chronological folds. The mode is `expanding` or `rolling`. Each fold stores its train, validation, and test block bounds, the embargo length, the purged blocks, the parameters, the source version, and the test P&L.

A training row is removed when its block or its label end reaches the test segment. `require_past` raises when such a row is still in the training set. The selector sees the purged training rows. The test scorer then receives the parameters from that call. Validation and embargo rows stay out of the selector.

Test segments do not share a block. Out-of-sample equity starts at the supplied capital and adds each test P&L once. A missing test P&L leaves the equity empty. A missing fold leaves it empty too.

This module does not call the chain.
