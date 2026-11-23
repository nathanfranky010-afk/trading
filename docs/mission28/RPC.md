# Mission 28 RPC trust

`record_rpc` stores one reading at `m28-rpc-v1`. `execution_enabled` stays false.

The state is `FAIL`. Supported specs stay 491, 492, and 493. The spec name stays `node-subtensor`. The gap is 5,301 blocks after 9,544,049. Spec 494 blocks are 0. Genesis was not checked. Job 109 stays paused at cursor 9,544,050. A second call returns the same row.

`tests/test_mission28_rpc.py` passed and rolled the row back. `btis_test` reached revision `0172_security_rpc`.
