# Mission 27 recovery observability

`record_recovery_observability` stores one reading at `m27-observability-v1`. `execution_enabled` stays false.

The state is `unknown`. Telemetry rows and trace IDs stay 0. The recovery point and the recovery time stay empty. Missing telemetry is not a successful restore. A second call returns the same row.

`tests/test_mission27_observability.py` passed and rolled the row back. `btis_test` reached revision `0163_recovery_observations`.
