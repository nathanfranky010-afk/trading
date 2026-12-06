Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 evidence

`record_evidence` in `app/backtesting/research_qa.py` stores one reading at `m25-evidence-v1`. `execution_enabled` stays false.

The state is `unverified`. The gap stays a stored observation. The paper outcome stays empty. No spec-494 block is stored. No observation was fabricated. A second call returns the same row.

`tests/test_mission25_evidence.py` passed and rolled the rows back.
