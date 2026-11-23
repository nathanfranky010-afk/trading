# Mission 23 calibration

`record_calibration` in `app/backtesting/learning.py` stores one reading at `m23-calibration-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Signal outcomes are 0. No stored score is a probability. Hit rate, horizon, calibration error, and discrimination stay empty. A second call returns the same row.

`tests/test_mission23_calibration.py` passed and rolled the rows back. `btis_test` is revision `0108_learning_calibrations`.
