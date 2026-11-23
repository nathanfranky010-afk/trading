# Mission 37 contract

The reliability contract is `m37-contract-v1` and `uncontracted`. The scope is the research database. Owner, service objective, and error budget stay empty. The observed alert constants are heartbeat 90 seconds, stall 180 seconds, and lag alert 10 blocks. Those constants are not an approved service objective.

The table is `btbs.reliability_contracts`, revision `0283_reliability_contracts`. `tests/test_mission37_contract.py` passed and rolled the row back.
