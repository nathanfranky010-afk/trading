Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 comparison

`record_champion` in `app/backtesting/research_orchestration.py` stores one reading at `m21-comparison-v1`. `execution_enabled` stays false.

The state is `not_compared`. Paper accounts are 0. No challenger is promoted and no account is opened. `posted_rao` stays empty. A second call returns the same row. The account count is unchanged after the write.

`tests/test_mission21_comparison.py` passed and rolled the row back. `btis_test` is revision `0089_research_champions`.
