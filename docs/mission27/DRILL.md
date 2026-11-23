# Mission 27 drill

`record_drill` stores one reading at `m27-drill-v1`. `execution_enabled` stays false.

The state is `not_run`. No drill was executed and no fault was injected. The checkpoint count is unchanged. Job 109 stays paused at cursor 9,544,050. A second call returns the same row.

`tests/test_mission27_drill.py` passed and rolled the row back. `btis_test` reached revision `0161_recovery_drills`.
