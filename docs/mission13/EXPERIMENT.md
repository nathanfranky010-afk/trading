# Mission 13 paper experiment

`open_experiment` in `app/backtesting/experiment.py` stores one experiment for a portfolio that already has an unchanged rebalance. The rule version is `m13-experiment-v1`. A repeat returns the stored row. `execution_enabled` stays false.

The stored reviews for `hold_tao`, `buy_and_hold`, and `momentum` are `refused`. `promote` on the momentum review raises `approval` and writes no account. The experiment state is `not_opened`, the reason is `no approved review is stored`, and `paper_account_id` stays empty. The intended capital is the portfolio's 100 TAO. That figure is not posted to a paper wallet.

No paper account, fill, or dry-run order is written. The test rolled the row back. `btis_test` is revision `0029_paper_experiments`.
