# Mission 25 statistics

`record_statistics` in `app/backtesting/research_qa.py` stores one reading at `m25-statistics-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. The holdout stays unsearched. `cross_subnet` stays false. Significance, calibration, and sample adequacy stay empty. Agreement is not a statistical result. Run 82 is not copied. A second call returns the same row.

`tests/test_mission25_statistics.py` passed and rolled the rows back.
