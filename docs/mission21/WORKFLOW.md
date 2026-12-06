Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 workflow

`record_workflow` in `app/backtesting/research_orchestration.py` stores one reading at `m21-workflow-v1`. `execution_enabled` stays false.

The state is `not_scheduled`. The twelve steps stay unrun: data readiness, dataset construction, features, candidate configuration, search, backtest, walk-forward, statistics, liquidity, portfolio, artifacts, and review. Scheduled jobs are 0. Dataset, trial, fold, and backtest-run counts are unchanged by the write. Job 109 stays `paused` at cursor 9,543,714. A second call returns the same row.

`tests/test_mission21_workflow.py` passed and rolled the row back. `btis_test` is revision `0083_research_workflows`.
