# Mission 19 protection

`record_protection` in `app/backtesting/stress_intelligence.py` stores one reading at `m19-protection-v1`. `execution_enabled` stays false.

The state is `not_transitioned`. Lifecycle rows are 0. No WATCH or SUSPENDED row is written. NORMAL and PROTECT are not stored states. `reactivate` raises approval. Exposure stays empty and is not increased. A second call returns the same row.

`tests/test_mission19_protection.py` passed and rolled the row back. `btis_test` is revision `0064_protection_readings`.
