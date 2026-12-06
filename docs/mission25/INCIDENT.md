Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 incident

`record_incident` in `app/backtesting/research_qa.py` stores one reading at `m25-incident-v1`. `execution_enabled` stays false.

The state is `preserved`. The gap and the failed certification stay. `reactivate` raises `approval`. No certification is restored. Paper accounts stay 0. A second call returns the same row.

`tests/test_mission25_incident.py` passed and rolled the rows back.
