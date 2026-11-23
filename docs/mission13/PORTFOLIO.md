# Mission 13 portfolio

`construct` in `app/backtesting/portfolio.py` stores one virtual book for an accepted dataset after the candidate rows exist. The policy version is `m13-cash-v1`. A repeat with the same capital returns the stored row. `execution_enabled` stays false.

No candidate is `selected`, so the book is cash: 10,000 basis points and the whole stated capital, 100 TAO. No subnet weight is stored. Liquidity sizing is `not_applied`. The checkpoint is block 9,555,569. Correlation rows at or before that block number 0, so the covariance status is `unavailable` and no coefficient is computed.

`shares` is the integer form of the rotation rule. Each selected name receives `floor(10000 / (n + 1))` basis points and cash receives the remainder, which keeps the sum at 10,000. Two names receive 3,333 each and cash receives 3,334. That path is not stored, because the current candidates are rejected.

The constructor does not open a paper account or a dry-run order. The test rolled the book back. `btis_test` is revision `0025_portfolio_versions`.
