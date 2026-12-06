Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 experiments

`record_experiment` in `app/backtesting/research_orchestration.py` stores one reading at `m21-experiment-v1`. `execution_enabled` stays false.

The state is `not_run`. Optimization trials are 0. Search is not invoked, and no second backtest engine is added. `copied_run_id` and `test_pnl_rao` stay empty. Run 82 remains the stored buy-and-hold result of −19,248,739 rao and is not copied into this row. The backtest-run count is unchanged. A second call returns the same row.

`tests/test_mission21_experiment.py` passed and rolled the row back. `btis_test` is revision `0085_research_experiments`.
