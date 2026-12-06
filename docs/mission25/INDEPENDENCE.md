Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 independence

`record_independence` in `app/backtesting/research_qa.py` stores one reading at `m25-independence-v1`. `execution_enabled` stays false.

The state is `unresolved`. The roles share one warehouse and code hashes that are `0`. Separate methods are absent. Independent reviewers are 0. Agreement is not proof. A second call returns the same row.

`tests/test_mission25_independence.py` passed and rolled the rows back.
