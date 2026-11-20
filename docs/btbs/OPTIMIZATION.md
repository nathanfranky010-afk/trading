# Optimization

`search` in `app/backtesting/optimize.py` runs a bounded grid or a seeded random draw. An axis with a low above its high, or a step below 1, is rejected before a trial starts. The search stops at the budget.

`TrainView` exposes rows at or before the training end. `holdout` raises `HoldoutSealed`. The search does not catch that error, so a trial cannot score the later rows and continue. The result field `holdout_score` stays empty.

Every attempt is stored, including a failure with an empty score. The selected index is the earliest completed score. Equal scores keep the earlier trial. The trial list stays in evaluation order.

The result carries the trial count and a warning that the scores were computed on the training window. The same seed repeats a random draw. This module does not call the chain.
