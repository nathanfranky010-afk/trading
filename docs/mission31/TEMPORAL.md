# Mission 31 temporal

Temporal integrity is `m31-temporal-v1` and `NOT_EVALUATED`. Stored block times do not reverse, and `inserted_at` is not before `block_time`. Feature rows and indicator rows are 0. Availability is unused.

The table is `btbs.data_temporal_checks`, revision `0207_data_temporal_checks`. `tests/test_mission31_temporal.py` passed and rolled the row back.
