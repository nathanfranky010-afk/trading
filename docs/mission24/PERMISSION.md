Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 permissions

`record_permission` in `app/backtesting/research_agents.py` stores one reading at `m24-permission-v1`. `execution_enabled` stays false.

The state is `refused`. The default is read-only. No tool is granted. Budget, timeout, and memory quota stay empty. A second call returns the same row.

`tests/test_mission24_permission.py` passed and rolled the rows back.
