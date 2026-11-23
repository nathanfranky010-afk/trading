# Mission 29 storage

Storage is `m29-storage-v1` and `NOT_EVALUATED`. The row stores the measured database size, the largest relation, and the index count. Analyze timestamps are absent, so `analyze_present` stays false. No index was created and `shared_buffers` was not changed.

The database grew after the new empty tables were committed, so the byte count is the live `pg_database_size` and stays above the audit size of 4,767,264,091. The largest relation remains `btis.subnet_pool_snapshots_b0009000000`.

The table is `btbs.performance_storage`, revision `0179_performance_storage`. `tests/test_mission29_storage.py` passed and rolled the row back.
