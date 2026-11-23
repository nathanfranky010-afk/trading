# Mission 23 cost

`record_cost` in `app/backtesting/learning.py` stores one reading at `m23-cost-v1`. `execution_enabled` stays false.

The state is `not_calibrated`. Six liquidity quotes are stored. One `price_impact` is null. Five are stored zeros. Learned price impact stays empty. No fill was calibrated. A second call returns the same row.

`tests/test_mission23_cost.py` passed and rolled the rows back. `btis_test` is revision `0109_learning_costs`.
