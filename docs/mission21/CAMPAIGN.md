Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 campaign

`record_campaign` in `app/backtesting/research_orchestration.py` stores one request at `m21-campaign-v1`. `execution_enabled` stays false.

The window is block 9,541,914 through the analytics checkpoint 9,555,569. The Mission 12 dataset read rejects it as `range_not_stored`. The stored gap is 5,637 blocks. `btbs.governance_versions` is absent, so the campaign is `not_authorized`. Trial, memory, and timeout budgets stay empty. No campaign job is started. Job 109 stays `paused` at cursor 9,543,714. The fingerprint is the sha256 of that refusal. A second call returns the same row. No accepted research dataset is stored.

`tests/test_mission21_campaign.py` passed and rolled both rows back. `btis_test` is revision `0081_research_campaigns`.
