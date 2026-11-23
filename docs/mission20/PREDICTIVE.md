# Mission 20 predictive risk

`record_predictive_risk` in `app/backtesting/regime_intelligence.py` stores one reading at `m20-predictive-v1`. `execution_enabled` stays false.

The status is `NOT_EVALUATED`. Stored VaR rows are 0. Conditional volatility, the liquidity-deterioration probability, and correlation stress stay empty. Correlation rows are 0. Approving risk decisions are 0, and the count is unchanged after the write. The reading does not bypass BTRS. A second call returns the same row.

`tests/test_mission20_predictive.py` passed and rolled the row back. `btis_test` is revision `0075_regime_predictive_risk`.
