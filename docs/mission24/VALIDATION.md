Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 validation

`record_validation` in `app/backtesting/research_agents.py` stores one reading at `m24-validation-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. The holdout stays unsearched. `cross_subnet` stays false. Significance stays empty. The research-agent conclusion is not copied. Run 82 is not copied. A second call returns the same row.

`tests/test_mission24_validation.py` passed and rolled the rows back.
