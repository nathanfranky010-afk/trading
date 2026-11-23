# Mission 25 governance

`record_governance` in `app/backtesting/research_qa.py` stores one reading at `m25-governance-v1`. `execution_enabled` stays false.

The state is `FAIL`. The Mission 16 decision stays `FAIL`. The Mission 22 release stays `REJECTED`. The Mission 24 decision stays `not_authorized`. `btbs.governance_versions` is absent. Certification does not authorize live trading. A second call returns the same row.

`tests/test_mission25_governance.py` passed and rolled the rows back.
