Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 adversarial review

`record_adversarial` in `app/backtesting/research_agents.py` stores one reading at `m24-adversarial-v1`. `execution_enabled` stays false.

The state is `abstained`. The preserved finding is the gap of 5,301 blocks after 9,544,049, the absent paper outcome, and the rejected release. No finding was deleted. A second call returns the same row.

`tests/test_mission24_adversarial.py` passed and rolled the rows back.
