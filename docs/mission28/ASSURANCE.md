# Mission 28 assurance

`record_assurance` stores one reading at `m28-assurance-v1`. `execution_enabled` stays false.

The state is `not_authorized`. The scope is the research database. Certified stays false. This reading does not authorize live trading. A second call returns the same row.

`tests/test_mission28_assurance.py` passed and rolled the row back. `btis_test` reached revision `0176_security_assurance`.
