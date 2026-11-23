# Mission 18 dataset

`record_dataset` in `app/backtesting/portfolio_intelligence.py` stores one request at `m18-dataset-v1`. `execution_enabled` stays false.

The window is block 9,541,914 through the analytics checkpoint 9,555,569. The Mission 12 dataset read rejects it as `range_not_stored`. The stored gap is 5,637 blocks. Filled returns are 0, and the return stays empty. The fingerprint is the sha256 of that rejection. A second call returns the same row. No accepted research dataset is stored.

`tests/test_mission18_dataset.py` passed and rolled both rows back. `btis_test` is revision `0047_portfolio_datasets`.
