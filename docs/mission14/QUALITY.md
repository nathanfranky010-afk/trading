# Mission 14 data quality

`observe` in `app/backtesting/quality.py` stores one reading at the dataset checkpoint after the drift rows exist. The rule version is `m14-quality-v1`. A repeat returns the stored row. `execution_enabled` stays false.

The status is `data_quality`. The regime gate is the existing sentence: 289 closed five-minute buckets are required and the stored count is short. No regime row and no correlation row are stored through block 9,555,569. The analytics checkpoint is that block, and the stored head is 9,558,473, so the lag is 2,904 blocks. `regime_label` stays empty. The reason does not name a bullish or bearish market.

The test rolled the row back. `btis_test` is revision `0034_monitoring_quality`.
