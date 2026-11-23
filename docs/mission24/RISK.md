# Mission 24 risk review

`record_risk` in `app/backtesting/research_agents.py` stores one reading at `m24-risk-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Correlation rows are 0. Virtual capital stays empty. BTRS decisions stay 0. No `APPROVE` decision is written. A second call returns the same row.

`tests/test_mission24_risk.py` passed and rolled the rows back.
