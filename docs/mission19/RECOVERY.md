# Mission 19 recovery

`record_recovery` in `app/backtesting/stress_intelligence.py` stores one reading at `m19-recovery-v1`. `execution_enabled` stays false.

Archive job 109 is cursor 9,543,714 and status `paused`. The stored error contains `historical_references`. Recovery time is `NOT_EVALUATED`. The job cursor and status are unchanged after the write. No checkpoint is deleted. No fault is injected. A second call returns the same row.

`tests/test_mission19_recovery.py` passed and rolled the row back. Job 109 remains paused at cursor 9,543,714. `btis_test` is revision `0067_stress_recoveries`.
