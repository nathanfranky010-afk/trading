# Mission 18 validation

`record_validation` in `app/backtesting/portfolio_intelligence.py` stores one row at `m18-validation-v1`. `execution_enabled` stays false.

The state is `not_scored`. Folds and stored test P&L rows are 0. No test P&L is written. The holdout was not searched. `cross_subnet` stays false. A second call returns the same row.

`tests/test_mission18_validation.py` passed and rolled the row back. `btis_test` is revision `0055_portfolio_validations`.
