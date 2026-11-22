# Robustness

Run 82 is one closed trade on netuid 1. The checks below use that stored sample. They do not predict a later return, and they do not start another runtime quote.

| Check | Result |
| --- | --- |
| Walk-forward | Withheld. One closed trade has no train segment and no test segment. The run selected no parameter, so there is no search to correct. |
| Reshuffle | 32 seeded shuffles. Every path is the same trade, and the drawdown is 19,248,739 rao. Reordering one trade does not measure pool dependence. |
| Recorded fee charged again | Ending cash 99,970,685,158 rao. This adds the stored fee of 10,066,103 rao on top of the fill. It is not a new quote. |
| Reserve | The 10 TAO order fits in the stored TAO reserve of 21,729.413674398 TAO at the buy block. The ending stays 99,980,751,261 rao. An order larger than the reserve leaves the ending empty. |
| Regimes | 0 regime rows in the range. P&L is not split by regime. |
| Execution delay | Withheld. A later block needs another `sim_swap`. |
| Subnet | Netuid 1 realized −19,248,739 rao. |

The chronological split, the purge of a label that reaches the test block, and the seeded reshuffle are implemented in `app/backtesting/walk.py` and `app/backtesting/montecarlo.py`. A stored run does not become a parameter search after it has finished.
