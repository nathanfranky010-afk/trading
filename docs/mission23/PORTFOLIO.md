# Mission 23 portfolio

`record_portfolio` in `app/backtesting/learning.py` stores one reading at `m23-portfolio-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Correlation rows are 0. Covariance, diversification, concentration, turnover, tail loss, and risk-adjusted utility stay empty. Virtual capital stays empty. A second call returns the same row.

`tests/test_mission23_portfolio.py` passed and rolled the rows back. `btis_test` is revision `0113_learning_portfolios`.
