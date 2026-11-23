# Mission 18 covariance

`record_covariance` in `app/backtesting/portfolio_intelligence.py` stores one reading at `m18-covariance-v1`. `execution_enabled` stays false.

The status is `unavailable`. Correlation rows through the analytics checkpoint are 0. The regime gate asks for 289 closed five-minute buckets. The same closed-bucket count used by the analytics pipeline is 317, so the bucket count is met. Distinct candle buckets remain a separate inventory figure. No shrinkage estimate and no condition number are stored. A second call returns the same row.

`tests/test_mission18_covariance.py` passed and rolled the row back. `btis_test` is revision `0048_portfolio_covariances`.
