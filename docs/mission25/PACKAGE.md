Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 package

`record_package` in `app/backtesting/research_qa.py` stores one reading at `m25-package-v1`. `execution_enabled` stays false.

The state is `ineligible`. The fingerprint identifies the refusal. The package is not certified. A second call returns the same row.

`tests/test_mission25_package.py` passed and rolled the rows back.
