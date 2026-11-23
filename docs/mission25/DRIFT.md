# Mission 25 drift

`record_drift` in `app/backtesting/research_qa.py` stores one reading at `m25-drift-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. The gap of 5,301 blocks after 9,544,049 is not a drift statistic. Threshold and uncertainty stay empty. A second call returns the same row.

`tests/test_mission25_drift.py` passed and rolled the rows back.
