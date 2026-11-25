# Runbook

## Run a simulation on stored blocks

Runs start from the command line and write to the research database (`BTIS_RESEARCH_DATABASE_URL`, or the test URL when that is unset). The command refuses to run when that URL is the main database. From the repository root:

```bash
set -a && . ./.env && set +a
PYTHONPATH=. .venv/bin/python -m app.workers.backtest run \
  --strategy buy_and_hold --netuids 1 \
  --from-block 9547568 --to-block 9547868 \
  --capital-tao 100 --order-size-tao 10
PYTHONPATH=. .venv/bin/python -m app.workers.backtest list
```

- `--order-size-tao` must be one of `quotes.sizes_tao`. `--strategy-config` takes JSON. `--seed` is stored in the run key.
- Exit status is 0 for completed, 1 for failed (the reasons are on the run), and 2 for an invalid request or a duplicate that is still running.
- The same request returns the stored run. A failed run reruns on the same row with `--retry`. Use `--retry` on a `running` run only when its process has exited, because there is no lock between processes.
- Quotes are fetched read-only from the archive endpoint as the walk needs them, at 2 to 26 seconds each. They are stored and reused. `btbs.max_quotes_per_run` caps the number of fetches.
- Results appear on `/btbs` in the research UI (port 8766), with run history, filters, run detail, equity curve, trades, limitations, and a comparison of selected runs.

Run the suite from the repository root. Export `BTIS_TEST_DATABASE_URL` from `.env`, set `PYTHONPATH` to the repository root, and unset `BTIS_LIVE_TESTS`. Then run `.venv/bin/pytest`. The database name must end in `_test`.

Leave production `btis` on its current revision. The suite upgrades and downgrades `btis_test`. Do not point the suite at the production URL.

`SUPPORTED_SPECS` is `{491, 492, 493, 494, 495}` for the collection parser. A later spec is refused by `assemble` before the block is written. Do not start `btis-live --collect` against production until that run is approved. Warehouse runs use `runtime-quote-v1` for specs 491 to 493. The fixture path keeps the spec 491 model. A live read requires `BTIS_LIVE_TESTS=1` and is not part of the default suite.

The research API is `app.api.app.create_app`. Serve it against the test database when you want to read stored runs. POST `/v1/backtests` and POST `/btbs` are not routes. The page labels rows as simulations.

What the fixture path shows: the captured spec 491 fee, a ledger that reconciles, a rejection that posts nothing, one shared TAO balance, a purged future label, and a sealed holdout.

What it does not show: a warehouse price. Production spot and fee columns are NULL, derived trade tables are empty, and the stored window is about 41 minutes. A fixture replay is not evidence of profit. `result_is_performance` stays false.

The in-memory ledger does not write `btbs.backtest_ledger_entries`. Insert a run only in `btis_test` when you need the API fixture. Do not sign, submit, or broadcast an extrinsic.
