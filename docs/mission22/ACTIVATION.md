# Mission 22 activation

`record_activation` in `app/backtesting/paper_release.py` stores one reading at `m22-activation-v1`. `execution_enabled` stays false.

The state is `refused`. The release is rechecked and stays `REJECTED`. `btbs.governance_versions` is absent. Preflight stays `FAIL`. The Mission 16 decision stays `FAIL`, including `governance_gate FAIL` and `live execution is not authorized`. `reactivate` raises `approval`. No paper account is opened. No strategy becomes `VALIDATED`. A second call returns the same row.

`tests/test_mission22_activation.py` passed and rolled the rows back. `btis_test` is revision `0099_paper_release_activations`.
