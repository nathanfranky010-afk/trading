# Mission 23 governance

`record_governance` in `app/backtesting/learning.py` stores one reading at `m23-governance-v1`. `execution_enabled` stays false.

The state is `FAIL`. The signing scan is clear. The Mission 16 decision stays `FAIL`. The Mission 22 release stays `REJECTED`. `btbs.governance_versions` is absent. Learning does not authorize a release. The evidence contains no URL. No strategy becomes `VALIDATED`, and no paper account is opened. A second call returns the same row.

`tests/test_mission23_governance.py` passed and rolled the rows back. `btis_test` is revision `0116_learning_governance`. Job 109 stays `paused` at cursor 9,544,050.
