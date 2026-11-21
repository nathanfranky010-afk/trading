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

The list accepts `limit`, an `id` cursor, `started_from` / `started_to`, `strategy`, `status`, and `netuid`. Sort is `id`. Rao amounts are JSON strings. A missing run is `not_found`. POST on these paths is not registered.

Each payload includes `simulation: true`. The run row keeps `execution_enabled` false and `result_is_performance` false. Compare returns the two runs in the requested order with their stored metrics, sets `controls_match` when range, netuids, capital, and order size agree, and leaves `ranked` empty.

`/btbs` lists up to 50 runs, filtered by `strategy`, `netuid`, and `status`. `?run=ID` adds the detail view: status, capital, final value, net P&L, total return, max drawdown, Sharpe, win rate, profit factor, the run's controls, an SVG equity curve, trades with fill amounts, all metrics, and the warnings, decision tallies, and coverage. `?compare=ID&compare=ID` adds a side-by-side table and notes when the controls differ. A missing run returns 404, and a non-numeric `run`, `netuid`, or `compare` returns 400. Forms use GET. The page has no control that starts a run.

The BTAS and BTSS routes are unchanged. `app.api.service` remains the warehouse read model. Neither factory submits a transaction.
