Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 provenance

`record_provenance` in `app/backtesting/research_agents.py` stores one reading at `m24-provenance-v1`. `execution_enabled` stays false.

The state is `unverified`. The measured gap is 5,301 blocks after 9,544,049. No stored block has spec 494. Event, observation, and availability times stay empty. No observation is fabricated. A second call returns the same row.

`tests/test_mission24_provenance.py` passed and rolled the rows back. `btis_test` is revision `0119_agent_provenance`.
