# Mission 12 search

`persist_search` in `app/backtesting/search_store.py` calls the existing training-only search and writes one `backtest_optimization_trials` row per attempt. The score is the number of training blocks after the momentum warm-up. It is not a return. `holdout_score` stays empty. `execution_enabled` stays false, and `result_is_performance` stays false.

The search accepts the ready `momentum` hypothesis. `mean_reversion` is refused while it is blocked. The axes are `ema_fast` and `ema_slow`. A pair that fails the existing rule, slow longer than fast, is kept as a failed trial. The grid stops at the budget. The same seed repeats a random draw, and a second call with the same inputs returns the stored run.

The training end used here is block 9,555,568. The dataset end, 9,555,569, is the holdout and is not scored. The stored quote fee on the training side is recorded beside the score. A quote after the training end is left out. Two warnings are stored: the scores came from the training window, and more than one parameter set was compared on that window.

The test rolled the new run and its trials back. The two stored `buy_and_hold` runs remain, and `backtest_optimization_trials` is empty.
