# Mission 17 reliability

`record_reliability` in `app/backtesting/reliability.py` stores one reading at `m17-reliability-v1`. `execution_enabled` stays false. Job 109 was not restarted.

The analytics lag is 2,904 blocks: live checkpoint 9,558,473 and candle checkpoint 9,555,569. Archive job 109 is `paused` at cursor 9,543,714. Recovery time is `NOT_EVALUATED`. Latency evidence is `not measured`, and no target is stored. A second call returns the same row.

`tests/test_mission17_reliability.py` passed and rolled the row back. `btis_test` is revision `0045_reliability_readings`.
