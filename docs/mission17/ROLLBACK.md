# Mission 17 rollback

`record_rollback` in `app/backtesting/rollback.py` stores one record at `m17-rollback-v1`. `execution_enabled` stays false.

Paper accounts and approved reviews are 0, so the state is `unavailable`. No approval id and no strategy status are restored. The twelve strategies stay `RESEARCH`. A second call returns the same row.

`tests/test_mission17_rollback.py` passed and rolled the row back. `btis_test` is revision `0044_operational_rollbacks`.
