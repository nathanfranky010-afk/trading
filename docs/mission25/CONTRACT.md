# Mission 25 contracts

`record_contract` in `app/backtesting/research_qa.py` stores one reading at `m25-contract-v1`. `execution_enabled` stays false.

The state is `uncontracted`. The nine roles abstain. The obligations `evidence`, `statistics`, `reproducibility`, `reliability`, `independence`, and `security` stay unmet. Eligibility stays false. Budget, timeout, and memory quota stay empty. No quality score is stored. A second call returns the same row.

`tests/test_mission25_contract.py` passed and rolled the row back.
