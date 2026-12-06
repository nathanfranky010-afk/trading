Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 coordinator

`record_coordinator` in `app/backtesting/research_agents.py` stores one reading at `m24-coordinator-v1`. `execution_enabled` stays false.

The state is `not_scheduled`. Tasks are 0. Dependency edges are 0. Scheduled jobs are 0. Job 109 stays `paused` at cursor 9,544,050. No privilege is escalated. A second call returns the same row.

`tests/test_mission24_coordinator.py` passed and rolled the rows back. `btis_test` is revision `0118_agent_coordinators`.
