# Mission 19 liquidity crisis

`record_liquidity_crisis` in `app/backtesting/stress_intelligence.py` stores one reading at `m19-liquidity-v1`. `execution_enabled` stays false.

The status is `not_applied`. The fee identity matches on all 6 stored quotes. Five quotes store a price impact of 0, and one stores an empty impact. A stored impact of 0 is not an exit cost. Capacity stays empty. No constant-product fill is coded. A second call returns the same row.

`tests/test_mission19_liquidity.py` passed and rolled the row back. `btis_test` is revision `0061_liquidity_crisis`.
