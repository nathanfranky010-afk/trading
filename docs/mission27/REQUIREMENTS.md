# Mission 27 requirements

`record_requirements` in `app/backtesting/disaster.py` stores one reading at `m27-requirements-v1`. `execution_enabled` stays false.

The state is `unknown`. The stored block count is 11,259. The gap of 5,301 blocks after 9,544,049 stays outside this database. Paper accounts stay 0. The recovery point and the recovery time stay empty. A second call returns the same row.

`tests/test_mission27_requirements.py` passed and rolled the row back. `btis_test` reached revision `0153_recovery_requirements`.
