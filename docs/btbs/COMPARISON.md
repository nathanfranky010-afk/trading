# Comparison

`compare` in `app/backtesting/compare.py` accepts runs that share the block window, data vintage, subnet list, starting capital, fee rate, reserve, and execution model. A mismatch raises `runs are not aligned`. The names stay in the order supplied. `ranked` stays empty. The pair field is the difference of total returns, and a larger profit does not move a name to the front.

A subnet with no attribution cell stays empty. It is not recorded as zero. The regime table keeps each run's own net TAO.

`difference_stderr` is the sample standard error of the paired period-return gaps. It stays empty when a path is missing, the lengths differ, or the sample has fewer than two periods. It is not a significance test and it is not a forecast.

`sensitivity` changes only the fee rate or the TAO reserve and returns the difference in net TAO. A missing rate or a missing reserve leaves the difference empty.

`exploratory` and `locked_out_of_sample` are separate labels. A locked comparison must carry the same config hash that was frozen. This module does not call the chain and does not rerun a strategy.
