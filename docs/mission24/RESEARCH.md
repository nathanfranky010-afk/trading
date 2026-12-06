Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 research agent

`record_research` in `app/backtesting/research_agents.py` stores one reading at `m24-research-v1`. `execution_enabled` stays false.

The state is `not_authorized`. Research campaigns are 0. The templates `hold_tao`, `buy_and_hold`, `momentum`, and `mean_reversion` stay unbound. The agent leaves its own campaign unauthorized. A second call returns the same row.

`tests/test_mission24_research.py` passed and rolled the rows back. `btis_test` is revision `0120_agent_research`.
