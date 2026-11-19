# Testing

Phase 01 has no BTSS tests. The audit queries were read-only SQL, not pytest.

The last recorded application suite, from BTAS Phase 12, is:

```text
BTIS/.venv/bin/pytest
```

Result recorded in `BTIS/docs/btas/PROGRESS.md`: **58 passed, 1 warning in 4.61s**. That suite does not open a chain socket. It does not prove the warehouse contents, and it does not exercise a strategy.

## Rules for later phases

- Database tests use a name ending in `_test` and roll back.
- Production `btis` is not migrated unless the request says so.
- Tests do not open a chain socket unless `BTIS_LIVE_TESTS=1`.
- NULL stays NULL.
- A future row must not change an earlier decision.
- Reused netuid is two lifecycle ids.
- Failed and transfer events are not trades.
- A strategy with invalid parameters fails before `evaluate`.
- Disabling a strategy yields no new signal.
- Replay of the same context yields the same decision id.
- A pending outcome is not stored as zero.

No freshness or latency target is set. The measured collector span is 208 blocks. Analytics throughput on that span was not measured because the derived tables are empty.
