# Mission 19 dataset

`record_dataset` in `app/backtesting/stress_intelligence.py` stores one request at `m19-dataset-v1`. `execution_enabled` stays false.

The window is block 9,541,914 through the analytics checkpoint 9,555,569. The Mission 12 dataset read rejects it as `range_not_stored`. The stored gap is 5,637 blocks. Filled returns are 0, and the return stays empty. The fingerprint is the sha256 of that rejection. A second call returns the same row. No accepted research dataset is stored.

`tests/test_mission19_dataset.py` passed and rolled both rows back. `btis_test` is revision `0058_stress_datasets`.
