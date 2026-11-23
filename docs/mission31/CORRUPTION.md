# Mission 31 corruption

The corruption test is `m31-corruption-v1` and `not_run`. The signing scan was clear. No row was deleted and no injection was sent. A clear scan is not a corruption test. The 2,459 quarantined issues stay in place.

The table is `btbs.data_corruptions`, revision `0214_data_corruptions`. `tests/test_mission31_corruption.py` passed and rolled the row back.
