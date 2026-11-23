# Mission 27 ingestion recovery

`record_ingestion` stores one reading at `m27-chain-v1`. `execution_enabled` stays false.

The state is `FAIL`. The gap of 5,301 blocks after 9,544,049 stays absent. No spec-494 block is stored. Rewind was not run. Job 109 stays paused at cursor 9,544,050. A second call returns the same row.

`tests/test_mission27_ingestion.py` passed and rolled the row back. `btis_test` reached revision `0155_recovery_ingestion`.
