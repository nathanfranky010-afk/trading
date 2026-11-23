# Mission 13 allocation methods

`evaluate` in `app/backtesting/allocation.py` stores six methods for one portfolio. The rule version is `m13-allocation-v1`. A repeat returns the stored rows. `execution_enabled` stays false. No weight is changed.

Equal weight is `applied`. The stored cash book matches the rotation share: 10,000 basis points in cash. The integer remainder of that share stays in cash when names are selected. None are selected here.

The other methods are `unavailable`. No risk policy stores `r` and `d`, so the budget floor is not applied. `btbs.risk_free_per_period` is not passed in, and a supplied rate is refused, so no volatility weight and no Sharpe ratio are computed. Mean-variance and a robust covariance stay unavailable because no correlation row is stored through block 9,555,569. Liquidity sizing stays unavailable because no subnet weight is stored.

The holdout block is 9,555,569, the dataset checkpoint. `holdout_scored` stays false. The evaluation does not read a return on that block. No paper account and no dry-run order are written. The test rolled the rows back. `btis_test` is revision `0026_allocation_methods`.
