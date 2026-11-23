# Mission 22 suspension

`record_suspension` in `app/backtesting/paper_release.py` stores one reading at `m22-suspension-v1`. `execution_enabled` stays false.

The state is `not_transitioned`. Active releases are 0. Approved releases are 0. `btbs.governance_versions` is absent. `reactivate` raises `approval`. No release is restored. Paper accounts stay 0. No strategy becomes `VALIDATED`. A second call returns the same row.

`tests/test_mission22_suspension.py` passed and rolled the row back. `btis_test` is revision `0101_paper_release_suspensions`.
