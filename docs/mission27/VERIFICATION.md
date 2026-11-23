# Mission 27 verification

`record_verification` stores one reading at `m27-verification-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. The backup stays `unverified` and ingestion stays `FAIL`. Certification stays false. A second call returns the same row.

`tests/test_mission27_verification.py` passed and rolled the row back. `btis_test` reached revision `0160_recovery_verifications`.
