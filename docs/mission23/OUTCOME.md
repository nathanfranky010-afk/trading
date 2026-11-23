# Mission 23 outcome

`record_outcome` in `app/backtesting/learning.py` stores one reading at `m23-outcome-v1`. `execution_enabled` stays false.

The state is `unreconciled`. Paper accounts, journal entries, fills, and legs are 0. The 1,536 signals stay `UNVALIDATED`. No score is a probability. Event time, observation time, and availability time stay empty. The fingerprint records that refusal. A second call returns the same row.

`tests/test_mission23_outcome.py` passed and rolled the row back. `btis_test` is revision `0105_learning_outcomes`.
