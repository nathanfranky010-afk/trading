# Mission 28 agent security

`record_agent_security` stores one reading at `m28-agent-v1`. `execution_enabled` stays false.

The state is `refused`. Agent contracts are 0. No tool was granted. Untrusted text does not change authority. A second call returns the same row.

`tests/test_mission28_agent.py` passed and rolled the row back. `btis_test` reached revision `0170_security_agents`.
