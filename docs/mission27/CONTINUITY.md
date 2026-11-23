# Mission 27 continuity

`record_continuity` stores one reading at `m27-continuity-v1`. `execution_enabled` stays false.

The state is `not_authorized`. No service was resumed. `reactivate` raises `approval`. A second call returns the same row.

`tests/test_mission27_continuity.py` passed and rolled the row back. `btis_test` reached revision `0162_recovery_continuity`.
