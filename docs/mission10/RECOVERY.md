# Mission 10 Phase 05 recovery

`tests/test_mission10_recovery.py` runs on `btis_test` and rolls back. The collector was not started. `tests/test_schema.py`, `tests/test_btss_schema.py`, and `tests/test_btbs_schema.py` were not run. `execution_enabled` stays false.

A validated fixture whose block is spec 494 is `unsupported_spec` from paper and posts no buy. The same spec is stored as a dry-run `REJECTED` order with no completion.

A continuation of that log is saved inside a nested transaction and then the nested transaction raises. The crashed order is gone. The spec refusal remains. Loading the log and saving it again adds no event.

A second log that reuses sequence 1 for a different order raises `illegal_transition` and leaves the event count unchanged. Halt then blocks a later order, so that order is not stored. After the outer rollback, dry-run orders and paper entries are empty.

`tests/test_service_recovery.py` covers the collector side that is already implemented: a chain error retries, a backfill resumes from its cursor without a duplicate, an advisory lock admits one holder, a missing database is temporary, and a service whose schema is behind the repository is refused. That file passed 25 tests and skipped 6. The schema-preflight test needs `BTIS_TEST_DATABASE_URL` in the process environment. `systemd-analyze` is not installed, so the unit-verify test stays skipped.
