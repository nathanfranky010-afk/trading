# Mission 16 recovery

`certify_recovery` in `app/backtesting/certification.py` reads archive job 109 and does not restart it. `execution_enabled` stays false.

The recovery reading is `CONDITIONAL`. Job 109 is paused at cursor 9,543,714. Its stored error is the archive `historical_references` budget. An order restart is `NOT_EVALUATED` because no dry-run order is stored. A second call returns the same row.

The rollback tests that were run are `tests/test_mission11_recovery.py`, `tests/test_mission10_recovery.py`, `tests/test_btps_account.py`, and `tests/test_btes_regression.py`. Together with `tests/test_mission16_recovery.py`, 7 tests passed. Paper accounts and dry-run orders were rolled back. No schema was dropped.

`tests/test_service_recovery.py` was not run. Its range replay deletes stored blocks around 9,542,320 and commits a backfill job. Those heights are already stored, and job 109 is still the archive reader.
