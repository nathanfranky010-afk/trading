# Mission 27 backups

`record_backup` stores one reading at `m27-backup-v1`. `execution_enabled` stays false.

The state is `unverified`. Manifests are 0. Archived WAL files are 0. Archive mode is off. Data checksums are off. No dump was taken. A second call returns the same row.

`tests/test_mission27_backup.py` passed and rolled the row back. `btis_test` reached revision `0154_recovery_backups`.
