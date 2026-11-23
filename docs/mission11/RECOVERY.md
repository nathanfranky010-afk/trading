# Mission 11 Phase 04 recovery

No service was restarted. `execution_enabled` stays false.

The live collector retry, the backfill cursor, the dry-run halt, and the crashed dry-run write already have tests. This phase covers three gaps around the collection job and the database sample.

A failed database sample alerts on the second failure. The next successful sample clears the failure count and the alert. A collection job paused for `ChainUnavailable: rate limit` records that error and a next run one second later, then four seconds later on attempt 3. The same job is not inserted twice. Marking it blocked clears the next run, and the health check reports `job_blocked` from that stored row. A nested change that raises leaves the blocked record in place. The outer transaction rolls back, so the `m11-gap` job is gone.

`tests/test_mission11_recovery.py` passed, two tests.
