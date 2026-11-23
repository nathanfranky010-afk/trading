# Mission 26 anomaly

`record_anomaly` stores one reading at `m26-anomaly-v1`. `execution_enabled` stays false.

The state is `observed`. The gap of 5,301 blocks and the analytics lag of 2,904 blocks stay visible. The change point stays empty. No containment was run. A second call returns the same row.

`tests/test_mission26_anomaly.py` passed and rolled the row back. `btis_test` reached revision `0146_telemetry_anomalies`.
