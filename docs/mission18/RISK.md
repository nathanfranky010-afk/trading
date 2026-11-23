# Mission 18 risk budget

`record_risk_budget` in `app/backtesting/portfolio_intelligence.py` stores one row at `m18-risk-v1`. `execution_enabled` stays false.

The state is `refused`. No risk policy has both `r` and `d`. Approving risk decisions stay 0, and this record does not write one. The stored budget and stop distance stay empty. A second call returns the same row.

`tests/test_mission18_risk.py` passed and rolled the row back. `btis_test` is revision `0052_portfolio_risk_budgets`.
