Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 resources

`record_budget` in `app/backtesting/research_orchestration.py` stores one reading at `m21-resource-v1`. `execution_enabled` stays false.

The state is `not_budgeted`. The experiment limit, concurrency, memory, storage, and timeout stay empty. No spend is stored. A second call returns the same row, so a retry does not record a spend. Job 109 stays `paused` at cursor 9,543,714.

`tests/test_mission21_budget.py` passed and rolled the row back. `btis_test` is revision `0084_research_budgets`.
