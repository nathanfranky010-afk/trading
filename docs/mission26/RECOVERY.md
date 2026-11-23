# Mission 26 recovery

`record_recovery` stores one reading at `m26-recovery-v1`. `execution_enabled` stays false.

The state is `not_authorized`. The recommendation does not repair the archive. `reactivate` raises `approval`. Job 109 stays paused at cursor 9,544,050. A second call returns the same row.

`tests/test_mission26_recovery.py` passed and rolled the row back. `btis_test` reached revision `0149_telemetry_recovery`.
