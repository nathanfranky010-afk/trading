# Mission 20 transitions

`record_transition` in `app/backtesting/regime_intelligence.py` stores one reading at `m20-transition-v1`. `execution_enabled` stays false.

The state is `not_observed`. Regime rows are 0, so stored change points are 0. The transition probability stays empty. The false-alarm count stays empty. No hysteresis length is stored. A second call returns the same row.

`tests/test_mission20_transition.py` passed and rolled the row back. `btis_test` is revision `0072_regime_transitions`.
