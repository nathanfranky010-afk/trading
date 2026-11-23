# Mission 25 security

`record_security` in `app/backtesting/research_qa.py` stores one reading at `m25-security-v1`. `execution_enabled` stays false.

The state is `refused`. The signing scan is clear. No tool is granted. Untrusted text does not change authorization. A second call returns the same row.

`tests/test_mission25_security.py` passed and rolled the rows back.
