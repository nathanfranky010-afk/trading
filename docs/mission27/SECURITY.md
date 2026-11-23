# Mission 27 recovery security

`record_recovery_security` stores one reading at `m27-security-v1`. `execution_enabled` stays false.

The state is `refused`. The signing scan is clear. No restore right is granted and no credential is stored. A second call returns the same row.

`tests/test_mission27_security.py` passed and rolled the row back. `btis_test` reached revision `0164_recovery_security`.
