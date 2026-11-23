# Mission 21 recovery

`record_recovery` in `app/backtesting/research_orchestration.py` stores one reading at `m21-recovery-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Recovery time is `NOT_EVALUATED`. Job 109 stays `paused` at cursor 9,543,714. The stored error is cited only by the marker `historical_references`. No worker was stopped, no checkpoint was deleted, and no fault was injected. Checkpoint count is unchanged. A second call returns the same row.

`tests/test_mission21_recovery.py` passed and rolled the row back. `btis_test` is revision `0092_research_recoveries`.
