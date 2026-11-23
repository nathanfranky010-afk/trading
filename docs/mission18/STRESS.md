# Mission 18 stress

`record_stress` in `app/backtesting/portfolio_intelligence.py` stores one row at `m18-stress-v1`. `execution_enabled` stays false.

The state is `not_observed`. Historical scenarios and synthetic scenarios are both 0. No observed decline is stored. No synthetic path is labeled as a chain event. A second call returns the same row.

`tests/test_mission18_stress.py` passed and rolled the row back. `btis_test` is revision `0054_portfolio_stress`.
