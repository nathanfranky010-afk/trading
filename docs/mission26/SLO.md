# Mission 26 service objectives

`record_slo` stores one reading at `m26-slo-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. The existing thresholds are a 90-second heartbeat, a 180-second checkpoint stall, and a 10-block lag alert. The objective and the error budget stay empty. A second call returns the same row.

`tests/test_mission26_slo.py` passed and rolled the row back. `btis_test` reached revision `0150_telemetry_slos`.
