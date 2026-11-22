# Simulations page

The page reads stored rows. It does not start a run.

| State | When it appears |
| --- | --- |
| `no_runs` | `btbs.backtest_runs` has no row and no filter is set. The sentence `No stored runs.` stays. |
| `insufficient_data` | The run failed because a stored input is missing. The codes include `no_strategy_checkpoint`, a missing block or pool field, an unknown spec, and `quote_unavailable`. |
| `failed` | The run failed for another reason, such as `quote_fetch_failed` or `simulation_error`. |
| `completed_no_trades` | The run completed and stored no fill. Run 80 is this state: seven rejected `no_quote` orders. |

A completed run with a fill, such as run 82, has no extra state. Its detail shows the config hash, seed, dataset `btbs-warehouse-v1`, quote policy `runtime_fetch`, the equity curve, and the drawdown from the stored peak. Sharpe stays withheld.

Filters are strategy, netuid, status, and the run's start time (`from`, `to`).
