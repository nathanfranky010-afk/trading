Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 statistics

`record_statistics` in `app/backtesting/research_orchestration.py` stores one reading at `m21-statistics-v1`. `execution_enabled` stays false.

The state is `not_evaluated`. Accepted research datasets are 0. The holdout is not searched. `cross_subnet` stays false. Significance stays empty, and no multiple-testing correction is applied. A second call returns the same row.

`tests/test_mission21_statistics.py` passed and rolled the row back. `btis_test` is revision `0086_research_statistics`.
