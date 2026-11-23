# Mission 22 approval

`record_approval` in `app/backtesting/paper_release.py` stores one reading at `m22-approval-v1`. `execution_enabled` stays false.

The state is `refused`. `btbs.governance_versions` is absent. `reactivate` raises `approval`. The Mission 16 sequence is recomputed and the decision stays `FAIL`, including `governance_gate FAIL` and `live execution is not authorized`. Research does not approve its own release. Approving risk decisions stay 0. No strategy is activated, none becomes `VALIDATED`, and no paper account is opened. A second call returns the same row.

`tests/test_mission22_approval.py` passed and rolled the rows back. `btis_test` is revision `0095_paper_release_approvals`.
