# Mission 23 gap

`record_gap` in `app/backtesting/learning.py` stores one reading at `m23-gap-v1`. `execution_enabled` stays false.

The state is `not_compared`. Paper observations are 0. Run 82 stays −19,248,739 rao and is not a paper observation. Uncertainty stays empty. The twelve comparison dimensions are named and unmeasured. Execution quality is not claimed. A second call returns the same row.

`tests/test_mission23_gap.py` passed and rolled the rows back. `btis_test` is revision `0107_learning_gaps`.
