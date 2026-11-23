# Mission 22 canary

`record_canary` in `app/backtesting/paper_release.py` stores one reading at `m22-canary-v1`. `execution_enabled` stays false.

The state is `refused`. No separate canary approval is stored. `btbs.governance_versions` is absent. `reactivate` raises `approval`. Virtual capital and exposure stay empty. Paper accounts stay 0, and no account is opened. The refusal is not an activation. No strategy becomes `VALIDATED`. A second call returns the same row.

`tests/test_mission22_canary.py` passed and rolled the row back. `btis_test` is revision `0098_paper_release_canaries`.
