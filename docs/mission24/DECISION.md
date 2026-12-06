Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 decision

`record_decision` in `app/backtesting/research_agents.py` stores one reading at `m24-decision-v1`. `execution_enabled` stays false.

The state is `not_authorized`. A recommendation is not an authorization. No release, promotion, or paper account is granted. `reactivate` raises `approval`. A second call returns the same row.

`tests/test_mission24_decision.py` passed and rolled the rows back.
