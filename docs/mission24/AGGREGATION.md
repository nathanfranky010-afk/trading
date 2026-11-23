# Mission 24 aggregation

`record_aggregation` in `app/backtesting/research_agents.py` stores one reading at `m24-aggregation-v1`. `execution_enabled` stays false.

The state is `unresolved`. The gap, the absent paper outcome, the rejected release, and the failed certification stay separate. Confidence stays empty. Agreement is not stored as proof. A second call returns the same row.

`tests/test_mission24_aggregation.py` passed and rolled the rows back.
