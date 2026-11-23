# Mission 11 Phase 03 freshness

`app/monitoring/freshness.py` reads stored rows. It does not advance a checkpoint, fill a gap, or start a worker. `execution_enabled` stays false.

The live thresholds stay the ones already in the health check: a sample older than 90 seconds, a live checkpoint older than 3 minutes, and a lag above 10 blocks. No new threshold was added. The regime, correlation, and score text is the stored health error, which still names the existing 289-bucket requirement.

On `btis_test` at 2026-11-22 21:00 UTC:

| Check | Status |
| --- | --- |
| Stored block numbers, duplicate hashes, parent links | HEALTHY |
| Checkpoint blocks stored, supported spec, signal lineage | HEALTHY |
| Chain freshness | BLOCKED. The live sample is older than 90 seconds. |
| Analytics lag | BLOCKED. Each analytics checkpoint that is behind names its block gap. |
| Regime, correlation, and score checkpoints | BLOCKED. The stored errors remain. |
| Signal freshness and risk expiry | BLOCKED. The watermark is behind the stored head, signals are not VALIDATED, and none has an expiry. No risk decision is stored. |
| Paper freshness | UNKNOWN. No paper account. |

`tests/test_mission11_freshness.py` passed. The live checkpoint block was unchanged after the read, and `operational_status` stayed empty.
