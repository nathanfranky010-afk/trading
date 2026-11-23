# Mission 20 walk-forward

`record_walk` in `app/backtesting/regime_intelligence.py` stores one reading at `m20-walk-v1`. `execution_enabled` stays false.

The state is `not_scored`. Accepted research datasets are 0. Folds are 0, and test P&L rows are 0. The test P&L stays empty. The holdout is not searched. `cross_subnet` stays false. A second call returns the same row.

`tests/test_mission20_walk.py` passed and rolled the row back. `btis_test` is revision `0077_regime_walks`.
