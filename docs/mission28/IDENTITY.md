# Mission 28 identity

`record_identity` stores one reading at `m28-identity-v1`. `execution_enabled` stays false.

The state is `not_authorized`. Workload identities are 0. The stored roles stay `viewer` and `admin`. One admin user is stored and viewer users are 0. Permission expiry stays empty. No tool was granted. A second call returns the same row.

`tests/test_mission28_identity.py` passed and rolled the row back. `btis_test` reached revision `0166_security_identities`.
