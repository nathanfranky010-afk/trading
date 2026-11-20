# Monte Carlo

`resample` in `app/backtesting/montecarlo.py` reorders the supplied trade P&L with a seed, or draws contiguous blocks with replacement until the path is the original length. The same seed repeats the draw.

`summarize` reports the drawdown, the ending TAO, and the return of each path. A path that touches zero or a negative balance counts as ruin. The return stays empty when the starting capital is not positive. `sample_drawdown` is an order statistic of those drawdowns. The note on the result says the figures describe the reshuffle. Reordering drops the dependence that comes from sharing one pool.

`stress_cost` subtracts a supplied TAO fee from each trade. A missing fee leaves the ending empty. `stress_liquidity` keeps the supplied P&L when every notional fits in the supplied reserve. A missing reserve, or a notional above that reserve, leaves the ending empty.

This module does not call the chain.
