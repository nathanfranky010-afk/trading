# Mission 17 champion comparison

`record_comparison` in `app/backtesting/champion.py` stores one comparison at `m17-compare-v1`. `execution_enabled` stays false.

Paper accounts, approved reviews, and `PAPER_ACTIVE` lifecycles are 0, so the state is `not_compared`. No capital is posted. A higher historical return is not stored as a recommendation. The twelve strategies stay `RESEARCH`. A second call returns the same row.

The existing research comparison in `app/backtesting/comparison.py` is unchanged. `tests/test_mission17_comparison.py` passed and rolled the row back. `btis_test` is revision `0042_champion_comparisons`.
