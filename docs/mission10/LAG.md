# Mission 10 Phase 06 lag

Read-only queries on `btis_test` on 2026-11-22. No row was written. The collector was not started. `execution_enabled` stays false. These figures replace the Phase 02 baseline only where a later stored row changed the clock. The block gap is the same.

## Collection

`live_blocks` is 9,558,473, spec 493. Its block time is 2026-11-21 19:02:24 America/New_York. The checkpoint row was written at 2026-11-22 02:18:00.

Every analytics checkpoint and the `btss_registry` watermark are 9,555,569, spec 493. That block time is 2026-11-21 09:17:36. The block gap is 2,904. The stored clock gap between those two block times is 9 hours, 44 minutes, and 48 seconds.

The analytics rows were written at 2026-11-21 21:41:54–21:41:55, except `analytics_liquidity`, which was written at 2026-11-22 01:35:22 and still names block 9,555,569. The strategy watermark was written at 2026-11-22 01:57:22.

## Strategy clock

1,536 strategy runs are `completed`, and none stores an error. They share one `evaluated_at`, 2026-11-22 01:57:22.288389. Each of the 1,536 signals is 16 hours, 39 minutes, and 46.288389 seconds after the block time of 9,555,569. A run row has `evaluated_at` and no start time, so that figure is the clock gap to the recorded evaluation.

## Health samples

`system_health` has 142 rows.

| Process | Rows | Stored lag | Error text |
| --- | ---: | --- | --- |
| `live` | 131 | 0 to 4,867 blocks | none |
| `strategies` | 1 | 2,256 blocks | none |
| `health` | 1 | none | `live_heartbeat_missing` |
| `btas:analytics_regimes` | 1 | none | needs 289 closed 5-minute buckets; 247 are stored |
| `btas:analytics_correlations` | 1 | none | the same 289-bucket requirement; 247 are stored |
| `btas:analytics_scores` | 1 | none | `analytics_regimes` has no checkpoint, with the same bucket count |
| Other analytics samples | 1 each | none | none |

The latest `live` sample is 2026-11-22 02:17:41. It records finalized height 9,560,645, committed height 9,558,426, lag 2,219, chain connected, and database ok. `cpu_ratio` and `rss_bytes` are empty on every live row. The checkpoint write at 02:18:00 is 47 blocks above that sample’s committed height, and no sample follows it.

The strategies sample at 02:06:00 records committed height 9,555,569, finalized height 9,557,825, and `rss_bytes` 83,267,584. Its `cpu_ratio` is empty. No other process stores CPU or RSS.

Regimes, correlations, and scores have a health row and no collection checkpoint. Their committed height is empty.

## What this read does not establish

Risk decisions, paper orders, and dry-run orders are 0, so those latencies have no stored duration. CPU is empty on 141 of 142 samples. Queue depth and worker recovery time have no stored series. One `count(*)` of the 9,123 stored blocks returned in 0.001328 seconds on this connection. That single read is not a service objective. No objective is set from this measurement.
