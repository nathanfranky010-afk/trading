# API

`app.api.app.create_app` serves the stored BTBS rows on GET:

- `/v1/backtests`
- `/v1/backtests/{run_id}`
- `/v1/backtests/{run_id}/metrics`
- `/v1/backtests/{run_id}/equity`
- `/v1/backtests/{run_id}/trades`
- `/v1/backtests/{run_id}/warnings`
- `/v1/backtests/{run_id}/manifest`
- `/v1/backtests/compare`
- `/btbs`

The list accepts `limit`, an `id` cursor, and `started_from` / `started_to`. Sort is `id`. Rao amounts are JSON strings. A missing run is `not_found`. POST on these paths is not registered.

Each payload includes `simulation: true`. The run row keeps `execution_enabled` false and `result_is_performance` false. Compare returns the two runs in the requested order and leaves `ranked` empty.

`/btbs` prints the stored statement, equity, drawdown of the stored TAO series, warnings, rejected trades, metrics, folds, and trials. A missing equity point leaves the drawdown empty. The page has no control that starts a run.

The BTAS and BTSS routes are unchanged. `app.api.service` remains the warehouse read model. Neither factory submits a transaction.
