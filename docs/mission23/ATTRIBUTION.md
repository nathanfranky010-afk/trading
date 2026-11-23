# Mission 23 attribution

`record_attribution` in `app/backtesting/learning.py` stores one reading at `m23-attribution-v1`. `execution_enabled` stays false.

The state is `not_attributed`. The outcome stays `unreconciled`. Journal entries are 0. Regime rows are 0. Strategy, subnet, regime, allocation, cost, turnover, risk, drawdown, liquidity, and interaction components stay empty. Uncertainty stays empty. Run 82 stays −19,248,739 rao and is not copied. A second call returns the same row.

`tests/test_mission23_attribution.py` passed and rolled the rows back. `btis_test` is revision `0106_learning_attributions`.
