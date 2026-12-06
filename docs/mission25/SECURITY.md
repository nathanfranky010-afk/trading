Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 security

`record_security` in `app/backtesting/research_qa.py` stores one reading at `m25-security-v1`. `execution_enabled` stays false.

The state is `refused`. The signing scan is clear. No tool is granted. Untrusted text does not change authorization. A second call returns the same row.

`tests/test_mission25_security.py` passed and rolled the rows back.
