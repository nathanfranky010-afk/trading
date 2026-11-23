# Mission 11 Phase 07 measurements

Read-only queries on `btis_test` on 2026-11-22. No row was written. The collector was not started. `execution_enabled` stays false. No service objective was added. The live rules already in code remain a heartbeat older than 90 seconds, a live checkpoint older than 3 minutes, and a lag above 10 blocks.

## Stored lag

`live_blocks` is still 9,558,473. Each of the eight analytics checkpoints is still 9,555,569, a gap of 2,904 blocks. The block count is 9,123.

`system_health` has 142 rows. Four have an error text: the regime, correlation, and score samples, and the one `live_heartbeat_missing` health sample. CPU is empty on every row. One strategies sample stores 83,267,584 bytes of RSS. All 1,536 strategy runs are completed and none stores an error.

Risk decisions, paper orders, and dry-run orders are empty, so those latencies have no stored duration. No collection interval is stored, so a throughput is not computed. Recovery time and worker uptime are not stored.

## This session’s reads

At 2026-11-23 01:55 UTC, one pass of the freshness checks returned in 0.148784 seconds and one pass of the seven status readings returned in 0.040940 seconds. One count of the 9,123 blocks returned in 0.001271 seconds. Those three reads are this connection only.

The freshness pass reported the stored window, duplicate hashes, parent links, checkpoint blocks, signal lineage, and runtime as HEALTHY. Chain freshness, analytics lag, the missing regime checkpoints, signal freshness, and risk expiry were BLOCKED. Paper freshness was UNKNOWN. The status pass reported BTIS, BTAS, BTSS, and BTRS as BLOCKED, and BTBS, BTPS, and BTES as UNKNOWN.
