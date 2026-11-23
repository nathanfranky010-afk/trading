# Mission 26 cause

`record_cause` stores one reading at `m26-cause-v1`. `execution_enabled` stays false.

The state is `hypothesized`. The confirmed cause and the confidence stay empty. Contradictory evidence stays retained. The stored error marker is `historical_references`. A second call returns the same row.

`tests/test_mission26_cause.py` passed and rolled the row back. `btis_test` reached revision `0147_telemetry_causes`.
