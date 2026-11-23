# Mission 18 liquidity

`record_liquidity` in `app/backtesting/portfolio_intelligence.py` stores one reading at `m18-liquidity-v1`. `execution_enabled` stays false.

The status is `not_applied`. Six quotes were checked, six fees matched `size_rao * fee_rate // 65535`, and none were unevaluated. Five stored price-impact values are 0 and one is empty. A stored 0 is not used as a measurement. Capacity stays empty. No subnet weight is stored. A second call returns the same row.

`tests/test_mission18_liquidity.py` passed and rolled the row back. `btis_test` is revision `0051_portfolio_liquidity`.
