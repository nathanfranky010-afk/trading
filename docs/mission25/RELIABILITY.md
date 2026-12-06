Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 reliability

`record_reliability` in `app/backtesting/research_qa.py` stores one reading at `m25-reliability-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Job 109 stays paused at cursor 9,544,050. No worker was stopped. No checkpoint was deleted. No fault was injected. Recovery time stays `NOT_EVALUATED`. A second call returns the same row.

`tests/test_mission25_reliability.py` passed and rolled the rows back.
