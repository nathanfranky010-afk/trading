# Mission 11 Phase 02 status

`app/monitoring/status.py` reads stored samples and checkpoints. It does not look for a running process and it does not start one. `execution_enabled` stays false.

The five statuses are HEALTHY, DEGRADED, BLOCKED, FAILED, and UNKNOWN. The live rules already in the health check decide the chain row: a sample older than 90 seconds is BLOCKED, a stored error is FAILED, lag above 10 blocks on a fresh sample is DEGRADED, and lag of 10 or less with a current checkpoint and a supported spec is HEALTHY. Analytics stays BLOCKED while a checkpoint is missing or behind the stored head. A strategy row with no validated signal, no expiry, or a watermark behind the stored head is BLOCKED. A backtest or paper row with no sample is UNKNOWN. A dry-run row with no sample and no order is UNKNOWN.

On the stored `btis_test` rows at 2026-11-22 21:00 UTC, BTIS, BTAS, BTSS, and BTRS are BLOCKED. BTBS, BTPS, and BTES are UNKNOWN. Each saved row keeps `source_at` from the evidence and `observed_at` from the check. The test then showed the same live checkpoint become HEALTHY, DEGRADED, and FAILED from samples inserted in that transaction. The transaction rolled back. `btis.operational_status` has 0 rows. Revision `0018_operational_status` is the schema change on `btis_test`. Production was not migrated.

`tests/test_mission11_status.py` passed.
