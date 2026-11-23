# Mission 27 recovery orchestration

`record_plan` stores one reading at `m27-orchestration-v1`. `execution_enabled` stays false.

The state is `not_authorized`. No stage was executed. Job 109 stays paused at cursor 9,544,050. A second call returns the same row.

`tests/test_mission27_plan.py` passed and rolled the row back. `btis_test` reached revision `0159_recovery_plans`.
