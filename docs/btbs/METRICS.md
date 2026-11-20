# Metrics

`measure` in `app/backtesting/metrics.py` reads a supplied equity path in TAO rao. It does not read the chain.

A period return is `(equity - previous) / previous`. The path is dropped when any previous equity is missing or not positive, so volatility, Sharpe, and Sortino stay empty. Total return uses the first and last point and stays empty when the first equity is missing or not positive, or when the path has a deposit or a withdrawal. USD return uses the first and last TAO/USD rates. One missing rate leaves it empty.

Sharpe and Sortino are per period. They stay empty unless the caller supplies a risk-free rate for the period. A zero rate is used only when the caller passes it. A flat path has volatility 0 and no Sharpe, because the divisor is 0. Annualized return and Calmar stay empty unless the span is at least the supplied `blocks_per_year`. A shorter window is not scaled up.

With no closed trades, win rate, profit factor, expectancy, fees, and tail loss stay empty. A sample of only losses has win rate 0 and profit factor 0. Average win stays empty when there is no win. Gross P&L is net P&L plus fees, and it stays empty when any fee is missing. Price impact stays empty unless every trade carries an observed impact. Capacity stays empty. There is no capacity formula in the market document.

Cash excess is the total return. A benchmark excess needs an aligned path with a defined return. Rejected orders are the count the caller supplies.

These figures describe the supplied path. They are not a forecast.
