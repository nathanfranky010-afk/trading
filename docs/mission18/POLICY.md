# Mission 18 policy

`record_policy` in `app/backtesting/portfolio_intelligence.py` stores one request at `m18-policy-v1`. `execution_enabled` stays false.

The state is `refused`. `btbs.governance_versions` is absent. `reactivate` still raises `approval`. No policy is activated. The twelve strategies stay `RESEARCH`. A second call returns the same row.

`tests/test_mission18_policy.py` passed and rolled the row back. `btis_test` is revision `0057_portfolio_policy_requests`.
