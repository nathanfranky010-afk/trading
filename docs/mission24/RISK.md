Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 risk review

`record_risk` in `app/backtesting/research_agents.py` stores one reading at `m24-risk-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Correlation rows are 0. Virtual capital stays empty. BTRS decisions stay 0. No `APPROVE` decision is written. A second call returns the same row.

`tests/test_mission24_risk.py` passed and rolled the rows back.
