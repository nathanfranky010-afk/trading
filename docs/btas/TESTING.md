# BTAS testing

Phase 01 has no new test module. The measurements in `BTIS_READINESS.md` are SQL counts, not a pytest run. Existing BTIS tests were not re-run for this audit. The last recorded full offline run remains the Phase 14 result in `docs/PROGRESS.md`: 71 passed, 1 skipped. That skip is the live chain smoke. Those tests do not prove the warehouse contents.

## Rules for later phases

- Database tests use a URL whose database name ends in `_test`, and they roll back.
- Tests do not open a chain socket unless `BTIS_LIVE_TESTS=1`.
- Fixture amounts that are not captured chain values are labeled as constructed.
- NULL stays NULL. Tests fail if a missing price becomes 0.
- A point-in-time test appends a later block and shows the earlier score unchanged. `tests/test_btas_handoff.py` exports cutoff 10, stores a score of 99 at block 11, and checks the cutoff-10 CSV bytes and checksum are unchanged. The command test checks `SET TRANSACTION READ ONLY` and a rollback.
- Reused netuid is two lifecycles, and rankings follow `lifecycle_id`.
- A failed or nested extrinsic does not become a trade unless the existing classifier says so.
- A reserve change without a classified trade does not become volume.
- Indicator warm-up below the required length is NULL.
- Correlation uses aligned returns. A pair below the minimum observation count is NULL.
- Score weights that are not the approved set fail validation.
- The same inputs produce the same rank order.
- A repeated alert inside the cooldown does not insert a second open row.
- Telegram delivery is off unless `btas.alerts.telegram.enabled` is true. Tests mock HTTP. A sent `alert_key` is not sent again inside `alert_cooldown_seconds` (default 3600), including a second call that stands in for a restart. A temporary failure backs off and stops after 3 attempts. The bot token is absent from the failure log. `make telegram-test` is covered without a network call. A delivery exception does not fail the analytics pass, and the live collector does not import the sender.
- Restart continues from the analysis checkpoint and does not move `live_blocks`.
- An analytics pass does not stop the live collector. That test is meaningful only once both processes run.

## Acceptance targets still to set

Freshness, query latency, and row-rate budgets are not numeric targets yet. The audit’s measured collector pace was about one finalized block each 12 seconds once it had caught up, with pool snapshots for 129 lifecycles. Analytics throughput was not measured. Phase 11 sets the budgets from a run, rather than from a guess in this document.
