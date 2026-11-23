# Mission 22 preflight

`record_preflight` in `app/backtesting/paper_release.py` stores one reading at `m22-preflight-v1`. `execution_enabled` stays false.

The state is `FAIL`. The chain has one gap of 5,637 blocks after 9,543,713. No runtime upgrade row reaches spec 493. Analytics candles are 2,904 blocks behind `live_blocks`. Job 109 stays `paused` at cursor 9,543,714. The code hash is unverifiable. The Mission 16 decision stays `FAIL`, including `governance_gate FAIL` and `live execution is not authorized`. No worker was started. A second call returns the same row.

`tests/test_mission22_preflight.py` passed and rolled the rows back. `btis_test` is revision `0096_paper_release_preflights`.
