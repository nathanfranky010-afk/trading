# Mission 14 baselines

`freeze` in `app/backtesting/baseline.py` stores one row per hypothesis bound to an accepted dataset. The rule version is `m14-baseline-v1`. A second call returns the stored row and does not rewrite it. `execution_enabled` stays false.

No fold stores a test P&L, so `hold_tao`, `buy_and_hold`, `momentum`, and `mean_reversion` are `INSUFFICIENT_DATA`. `reference_pnl_rao` stays empty. The simulation total on run 82 is not read. The checkpoint and the unscored holdout are block 9,555,569. The dataset checksum and the hypothesis config hash are stored. The minimum closed-trade count is 2, from the existing reshuffle split. The paper journal has no entries. The note is the reshuffle note, and it does not predict a later return.

The test rolled the rows back. `btis_test` is revision `0031_monitoring_baselines`.
