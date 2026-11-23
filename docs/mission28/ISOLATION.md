# Mission 28 isolation

`record_isolation` stores one reading at `m28-isolation-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Schemas `btis`, `btss`, `btbs`, `btrs`, `btps`, and `btes` are present. The `btas` schema is absent. A network policy stays empty. Execution was not granted. A second call returns the same row.

`tests/test_mission28_isolation.py` passed and rolled the row back. `btis_test` reached revision `0167_security_isolation`.
