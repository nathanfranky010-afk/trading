# Mission 18 capital efficiency

`record_efficiency` in `app/backtesting/portfolio_intelligence.py` stores one reading at `m18-efficiency-v1`. `execution_enabled` stays false.

Paper accounts and journal entries are 0, so the status is `INSUFFICIENT_DATA`. Utilization, unallocated capital, turnover, and drawdown contribution stay empty. Run 82 keeps its stored net of −19,248,739 rao and is not a marginal contribution. A second call returns the same row.

`tests/test_mission18_efficiency.py` passed and rolled the row back. `btis_test` is revision `0049_capital_efficiency`.
