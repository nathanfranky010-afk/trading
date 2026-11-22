# Performance metrics

Definitions used by `app/backtesting/metrics.py`. A missing input stays empty. An empty value is rendered as withheld. It is not stored or shown as zero.

Amounts are integer rao. A return is a `Decimal` ratio. One TAO is 1e9 rao.

## Sample

Simple returns are `(equity_t - equity_(t-1)) / equity_(t-1)` at the decision points. The sample size is the number of those returns. Volatility uses the sample standard deviation, divisor `n - 1`, and needs at least two returns. Run 82 has 8 decision returns and 1 closed trade. That is one round trip, not a confidence interval.

## Metrics

| Metric | Definition | Empty when |
| --- | --- | --- |
| Net P&L | `final_equity - initial_equity`, in rao, after the runtime quote and its fee | An equity endpoint is missing |
| Total return | Net P&L / initial equity | Initial equity is missing or not positive, or the path has a deposit or withdrawal |
| Max drawdown | Largest drop from a peak equity to a later trough, in rao | Any equity point is missing |
| Sharpe | `(mean decision return - risk_free_per_period) / sample standard deviation` | The rate is unset, the deviation is 0, or there are fewer than two returns. Not annualized |
| Sortino | `(mean decision return - risk_free_per_period) / downside deviation`. Downside squares `min(return - rate, 0)` and divides by `n - 1` | The rate is unset, there are fewer than two returns, or every return is at least the rate |
| Win rate | Count of closed trades with P&L above 0, divided by the count of closed trades | There is no closed trade |
| Profit factor | Sum of winning P&L divided by the absolute sum of losing P&L | There is no closed trade, or there is no losing trade. A path of only losses is 0 |
| Turnover | Sum of filled TAO notionals divided by the average equity of the path | A fill total or an equity point is missing |
| Exposure | Blocks from each open to its close, divided by the equity span. One open position runs through the last decision | The span is missing or not positive |

`blocks_per_year` is unset, so the annualized return and the Calmar ratio stay empty. USD return stays empty because no TAO/USD price is stored.

## Benchmarks

Holding TAO over the same blocks has return 0. Excess over holding TAO is the strategy's total return.

The spot round trip spends the filled TAO size at the entry spot and marks that alpha at the exit spot:

`alpha = size_tao_rao * 1e9 // entry_spot_rao`

`exit_tao_rao = alpha * exit_spot_rao // 1e9`

The unspent cash is unchanged. The fee and the runtime quote are not in this baseline. It is reported only for a run with one filled buy and one filled sell.

## Run 82

Net P&L is −19,248,739 rao on 100 TAO, a total return of −0.00019248739. Max drawdown equals that loss because the path ends at the trough. The one closed trade is a loss, so the win rate is 0 and the profit factor is 0. Sharpe and Sortino are withheld. The entry and exit spots make the spot round trip miss zero by the integer truncation of 1 rao, shown as −0.0000%. The strategy's excess over that spot round trip is the same −1.92 basis points. The round trip covers the whole equity span, so the exposure ratio is 1.
