# Mission 22 reliability

`record_reliability` in `app/backtesting/paper_release.py` stores one reading at `m22-reliability-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Recovery time is `NOT_EVALUATED`. Job 109 stays `paused` at cursor 9,543,714. The stored error is cited only by the marker `historical_references`. No worker was stopped, no checkpoint was deleted, and no fault was injected. Checkpoint count is unchanged. A second call returns the same row.

`tests/test_mission22_reliability.py` passed and rolled the row back. `btis_test` is revision `0103_paper_release_reliabilities`.
