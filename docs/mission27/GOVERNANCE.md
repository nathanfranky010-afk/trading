# Mission 27 governance recovery

`record_authority` stores one reading at `m27-governance-v1`. `execution_enabled` stays false.

The state is `not_authorized`. Governance versions stay absent. Certifications stay 0. `reactivate` raises `approval`. No authority was revived. A second call returns the same row.

`tests/test_mission27_governance.py` passed and rolled the row back. `btis_test` reached revision `0158_recovery_governance`.
