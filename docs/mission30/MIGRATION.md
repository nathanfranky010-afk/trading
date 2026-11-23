# Mission 30 migration

Migration safety is `m30-migration-v1` and `not_authorized`. Archive mode is off, the archived count is 0, and data checksums are off. Backup rows are 0. No dry run was stored and production was not migrated.

The table is `btbs.release_migrations`, revision `0194_release_migrations`. `tests/test_mission30_migration.py` passed and rolled the row back.
