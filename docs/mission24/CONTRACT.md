Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 contracts

`record_contract` in `app/backtesting/research_agents.py` stores one reading at `m24-contract-v1`. `execution_enabled` stays false.

The state is `uncontracted`. The roles are `coordinator`, `provenance`, `research`, `validation`, `adversarial`, `portfolio`, `risk`, `aggregation`, and `decision`. Each role abstains. Authority stays empty. No tool is granted. No strategy becomes `VALIDATED`, and no paper account is opened. A second call returns the same row.

`tests/test_mission24_contract.py` passed and rolled the row back. `btis_test` is revision `0117_agent_contracts`.
