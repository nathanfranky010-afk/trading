# Runbook

Run the suite from the repository root. Export `BTIS_TEST_DATABASE_URL` from `.env`, set `PYTHONPATH` to the repository root, and unset `BTIS_LIVE_TESTS`. Then run `.venv/bin/pytest`. The database name must end in `_test`.

Leave production `btis` on its current revision. The suite upgrades and downgrades `btis_test`. Do not point the suite at the production URL.

`SUPPORTED_SPECS` is `{491, 492}` for the collection parser. Spec 493 still fails `SdkChainReader.connect`. Do not start `btis-live --collect` against production until that run is approved. The backtest execution model remains spec 491. A live read requires `BTIS_LIVE_TESTS=1` and is not part of the default suite.

The research API is `app.api.app.create_app`. Serve it against the test database when you want to read stored runs. POST `/v1/backtests` and POST `/btbs` are not routes. The page labels rows as simulations.

What the fixture path shows: the captured spec 491 fee, a ledger that reconciles, a rejection that posts nothing, one shared TAO balance, a purged future label, and a sealed holdout.

What it does not show: a warehouse price. Production spot and fee columns are NULL, derived trade tables are empty, and the stored window is about 41 minutes. A fixture replay is not evidence of profit. `result_is_performance` stays false.

The in-memory ledger does not write `btbs.backtest_ledger_entries`. Insert a run only in `btis_test` when you need the API fixture. Do not sign, submit, or broadcast an extrinsic.
