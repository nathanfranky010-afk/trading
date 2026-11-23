# Mission 20 dataset

`record_dataset` in `app/backtesting/regime_intelligence.py` stores one request at `m20-dataset-v1`. `execution_enabled` stays false.

The window is block 9,541,914 through the analytics checkpoint 9,555,569. The Mission 12 dataset read rejects it as `range_not_stored`. The stored gap is 5,637 blocks. Regime rows are 0. Filled labels and filled returns are 0, and the label and return stay empty. The fingerprint is the sha256 of that rejection. A second call returns the same row. No accepted research dataset is stored.

`tests/test_mission20_dataset.py` passed and rolled both rows back. `btis_test` is revision `0069_regime_datasets`.
