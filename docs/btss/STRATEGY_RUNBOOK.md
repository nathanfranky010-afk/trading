# Strategy pass — test mode

The unit files in `deployment/systemd/` are not installed. This runbook is the manual test-mode pass. It does not enable execution, and it does not open a database whose name does not end in `_test`.

## Command

From the repository, with the project environment loaded and the test URL selected:

```text
BTIS_MODE=test python -m app.workers.strategies
BTIS_MODE=test python -m app.workers.strategies --run
```

`BTIS_DATABASE_URL` must be the test database. A manual run without `BTIS_MODE` is held to test mode and refuses any other database name. The first command checks configuration and does not connect. The second command takes the `strategies` advisory lock, evaluates, and commits.

## What one pass does

The decision block cannot pass `live_blocks` or a stored `analytics_candles`, `analytics_flows`, or `analytics_whales` checkpoint. The first pass evaluates that coverage block. A later pass evaluates at most 8 new finished 5-minute bars after the `btss_registry` watermark. The watermark moves to the last bar that pass finishes. A bar with no stored block stops the batch. A pass that is already at the coverage block stores nothing and leaves the watermark where it is.

`SIGTERM` or `SIGINT` before commit rolls the transaction back. The watermark stays on the last committed decision. A database error is retried once, 2 seconds later. The second failure exits 75. The lock being held exits 0. Configuration exits 78.

The log line carries `status`, `stored`, `rejected`, `decision`, `watermark`, `ingestion`, `lag_blocks`, and `elapsed`. A `system_health` row with process `strategies` stores the same watermark and lag. `execution_enabled` stays false.

## Schedule, when units are installed later

`btis-analytics.timer` starts `btis-analytics.service` five minutes after the previous pass ends. That service runs `python -m app.workers.analytics --run` and, only if that exits 0, `python -m app.workers.strategies --run`. Do not install or enable the units from this runbook. Do not run a second strategy pass against the same database while one holds the `strategies` lock. The second pass exits 0 and skips.
