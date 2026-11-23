# Mission 16 freshness

`certify_freshness` in `app/backtesting/certification.py` reads the stored checkpoints and the BTAS status from `app.monitoring.status`. It does not move a checkpoint. `execution_enabled` stays false.

The freshness reading is `FAIL`. Analytics lag is 2,904 blocks: the live checkpoint is 9,558,473 and the candle checkpoint is 9,555,569. BTAS is `BLOCKED`. Recovery time is `NOT_EVALUATED`. One warning named `analytics_checkpoint_behind` is opened. A second call returns the same row and does not open another incident.

`tests/test_mission16_freshness.py` passed and rolled the reading and the incident back. The schema head stays `0037_certification_requirements`.
