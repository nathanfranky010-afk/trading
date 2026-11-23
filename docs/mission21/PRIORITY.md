# Mission 21 priority

`record_priority` in `app/backtesting/research_orchestration.py` stores one reading at `m21-priority-v1`. `execution_enabled` stays false.

The state is `not_prioritized`. Information gain stays empty. The reading does not override the empty statistical validation or the empty resource budget. Stored statistics and budgets stay 0. A second call returns the same row.

`tests/test_mission21_priority.py` passed and rolled the row back. `btis_test` is revision `0087_research_priorities`.
