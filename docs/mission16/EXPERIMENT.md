# Mission 16 experiment

`certify_experiment` in `app/backtesting/certification.py` records the paper observation at `m16-experiment-v1`. It does not call `open_account`. `execution_enabled` stays false.

The reading is `FAIL`. The evidence is `not_opened`. There are 0 paper accounts and 0 approved reviews. The stored chain still has a gap of 5,637 blocks. A second call returns the same row.

`tests/test_mission16_experiment.py` passed and rolled the row back. The schema head stays `0037_certification_requirements`.
