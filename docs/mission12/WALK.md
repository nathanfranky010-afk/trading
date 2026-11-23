# Mission 12 walk-forward

`persist_walk` in `app/backtesting/walk_store.py` calls the existing walk-forward builder and writes one `backtest_validation_folds` row per test segment. Parameters are the momentum values already stored on the hypothesis: EMA 12 and 26, and a 24-bar return. They are copied before the test segment is scored. `execution_enabled` stays false, and `result_is_performance` stays false.

The samples are the stored blocks from 9,549,351 through 9,555,568. Block 9,555,569 is the holdout and is not a training row or a test row. A label horizon of one block means the label ends on the next stored block. The row whose label ends on the first test block is purged, and that block number is stored on the fold. Test segments do not share a block.

No test P&L is stored. Out-of-sample equity stays empty, and the run records `test_pnl_not_observed`. Expanding and rolling are separate runs. A second call with the same inputs returns the stored run. `mean_reversion` is refused while it is blocked.

The test rolled both runs back. The two stored `buy_and_hold` runs remain, and `backtest_validation_folds` is empty.
