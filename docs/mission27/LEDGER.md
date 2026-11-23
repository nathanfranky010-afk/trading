# Mission 27 ledger recovery

`record_ledger` stores one reading at `m27-ledger-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Paper accounts, entries, fills, orders, and risk decisions stay 0. No balance was adjusted. A second call returns the same row.

`tests/test_mission27_ledger.py` passed and rolled the row back. `btis_test` reached revision `0157_recovery_ledgers`.
