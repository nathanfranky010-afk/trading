# Mission 28 control

`record_control` stores one reading at `m28-governance-v1`. `execution_enabled` stays false.

The state is `not_authorized`. Risk decisions and paper accounts are 0. `reactivate` raises `approval`. `open_account` was not called. A second call returns the same row.

`tests/test_mission28_control.py` passed and rolled the row back. `btis_test` reached revision `0173_security_controls`.
