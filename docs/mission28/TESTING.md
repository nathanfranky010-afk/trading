# Mission 28 adversarial testing

`record_adversarial` stores one reading at `m28-testing-v1`. `execution_enabled` stays false.

The state is `not_run`. The signing scan is clear. No injection was sent and no database was dropped. A clear scan is not a completed adversarial test. A second call returns the same row.

`tests/test_mission28_testing.py` passed and rolled the row back. `btis_test` reached revision `0175_security_tests`.
