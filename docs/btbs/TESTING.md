# Testing

The suite lives under `tests/`. Database tests require a URL whose database name ends in `_test` and roll back, except tests that migrate `btis_test`. Live chain tests stay skipped unless `BTIS_LIVE_TESTS=1`. The default command does not load `.env` by itself.

From the repository root, with `PYTHONPATH` set to that root and `BTIS_TEST_DATABASE_URL` exported:

```text
unset BTIS_LIVE_TESTS
BTIS/.venv/bin/pytest
```

Phase 15 result: **183 passed, 1 skipped, 1 warning in 8.03s**. The skip is the live chain test. The warning is the Starlette note that `httpx2` is not installed.

`tests/test_btbs_e2e.py` walks one fixture from an unconfigured intent, through the captured spec 491 fee, a reconciled ledger, a risk rejection, a shared-capital spend, a leakage check, and a sealed holdout. It also checks that the API module does not register POST for the backtest routes.

A BTBS test must not open a socket unless the live flag is set, must not submit an extrinsic, and must not write production `btis`.
