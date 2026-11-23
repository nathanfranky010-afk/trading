# Mission 18 rebalance

`record_rebalance` in `app/backtesting/portfolio_intelligence.py` stores one row at `m18-rebalance-v1`. `execution_enabled` stays false.

Prior weights and paper accounts are 0, so the state is `unavailable`. Turnover stays empty. Trade count is 0. No dry-run order and no Mission 13 rebalance decision are written. A second call returns the same row.

`tests/test_mission18_rebalance.py` passed and rolled the row back. `btis_test` is revision `0053_portfolio_rebalances`.
