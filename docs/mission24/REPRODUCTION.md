Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 reproduction

`record_reproduction` in `app/backtesting/research_agents.py` stores one reading at `m24-reproduction-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Twelve strategy versions have code hash `0`, so the agent version is unverifiable. Seeds stay empty. A second call returns the same row.

`tests/test_mission24_reproduction.py` passed and rolled the rows back.
