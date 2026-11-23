# Mission 23 degradation

`record_degradation` in `app/backtesting/learning.py` stores one reading at `m23-degradation-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Monitoring drift rows are 0. Closed paper trades are 0. No sequential statistic and no false-alarm rate are stored. The safety reading is the Mission 16 decision `FAIL`. A second call returns the same row.

`tests/test_mission23_degradation.py` passed and rolled the rows back. `btis_test` is revision `0110_learning_degradations`.
