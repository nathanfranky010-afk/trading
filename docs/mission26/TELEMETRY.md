# Mission 26 telemetry

`record_telemetry` in `app/backtesting/observability.py` stores one reading at `m26-telemetry-v1`. `execution_enabled` stays false.

The state is `unknown`. Correlation IDs, traces, and spans are 0. Event time, observation time, availability time, retention, and the resource limit stay empty. No correlation ID is invented. A second call returns the same row.

`tests/test_mission26_telemetry.py` passed and rolled the row back. `btis_test` reached revision `0141_telemetry_contracts`.
