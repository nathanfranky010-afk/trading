# Mission 28 data security

`record_data_security` stores one reading at `m28-data-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Admin paths are `/docs`, `/redoc`, `/openapi.json`, and `/admin`. `btis_writer` has select, insert, update, and delete on `auth.users`. That grant was recorded and not changed. Object authorization and tamper evidence stay absent. Login attempts are 5, lockout is 15 minutes, sessions last 12 hours, tokens last 90 days, and `secure_cookie` stays false. A second call returns the same row.

`tests/test_mission28_data.py` passed and rolled the row back. `btis_test` reached revision `0171_security_data`.
