# Mission 23 lifecycle

`record_lifecycle` in `app/backtesting/learning.py` stores one reading at `m23-lifecycle-v1`. `execution_enabled` stays false.

The state is `not_recommended`. `RETAIN`, `WATCH`, `REVIEW`, `REDUCE`, `SUSPEND`, `RETIREMENT_REVIEW`, and `RETIRE` are not written. `reactivate` raises `approval`. Approving risk decisions stay 0. No strategy becomes `VALIDATED`. A second call returns the same row.

`tests/test_mission23_lifecycle.py` passed and rolled the rows back. `btis_test` is revision `0114_learning_lifecycles`. Job 109 stays `paused` at cursor 9,544,050.

The stored chain gap is now 5,301 blocks after 9,544,049. `tests/test_mission23_safeguard.py` expects that measured gap. Its revision pin stays `0112_learning_safeguards` until the acceptance suite repins the older head checks.
