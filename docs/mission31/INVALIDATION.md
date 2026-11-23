# Mission 31 invalidation

Invalidation is `m31-invalidation-v1` and `not_authorized`. Paper accounts are 0. No strategy is `VALIDATED`. Signals are 1,536, all `UNVALIDATED`. No historical row was rewritten.

The table is `btbs.data_invalidations`, revision `0213_data_invalidations`. `tests/test_mission31_invalidation.py` passed and rolled the row back.
