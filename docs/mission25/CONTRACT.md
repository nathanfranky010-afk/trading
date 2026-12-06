Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 contracts

`record_contract` in `app/backtesting/research_qa.py` stores one reading at `m25-contract-v1`. `execution_enabled` stays false.

The state is `uncontracted`. The nine roles abstain. The obligations `evidence`, `statistics`, `reproducibility`, `reliability`, `independence`, and `security` stay unmet. Eligibility stays false. Budget, timeout, and memory quota stay empty. No quality score is stored. A second call returns the same row.

`tests/test_mission25_contract.py` passed and rolled the row back.
