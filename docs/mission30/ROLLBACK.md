# Mission 30 rollback

Rollback readiness is `m30-rollback-v1` and `not_authorized`. Backup rows are 0, so rollback is not eligible. No authority was revived. `rewind_above` was not called.

The table is `btbs.release_rollbacks`, revision `0199_release_rollbacks`. `tests/test_mission30_rollback.py` passed and rolled the row back.
