Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 priority

`record_priority` in `app/backtesting/research_orchestration.py` stores one reading at `m21-priority-v1`. `execution_enabled` stays false.

The state is `not_prioritized`. Information gain stays empty. The reading does not override the empty statistical validation or the empty resource budget. Stored statistics and budgets stay 0. A second call returns the same row.

`tests/test_mission21_priority.py` passed and rolled the row back. `btis_test` is revision `0087_research_priorities`.
