# Ranking-edge pre-registration v1

Written before any ranking result is read. Every number is a default the owner can change. A change after the first stored result is a new pre-registration, and every variant that was ever run still counts as a trial. The sha256 of this file is stored on every report.

This is not a measured BTIS result and it is not a strategy approval.

## Window and folds

- The test window is the set of decision slots supplied to the run. Slots are chronological.
- Horizon is one value: 24 closed 5-minute bars, the `return_bars` of momentum version 0. The fixture uses 25 blocks per bar, so the horizon is 600 blocks.
- Embargo is 600 blocks, the same length as the horizon. Outcome windows do not overlap across folds. Labels that reach the next test segment are purged with `app.backtesting.walk.require_past`.
- Folds are four contiguous chronological groups. The last fold is the holdout. It is scored once per final candidate and is not used to choose among variants.

## Eligibility and order

- Eligibility version `shortlist-eligibility-v1`.
- Reference order size 1 TAO.
- Shortlist size 3. Ties break by lifecycle id.
- Starting capital 100 TAO.
- Entry is the frozen shortlist. Exit is the horizon, unless a stop at distance 0.05 or a deregistration comes first.
- Fill delay for the primary test: 1 block.
- Pool-share cap 0.02. Impact cap 0.05 round trip. Exit impact cap 0.05. Adverse move cap 0.02.
- Maximum open positions 3. Maximum subnet share 0.34. Maximum total exposure 0.90. Minimum cash 1 TAO.
- Kill drawdown 10 percent of starting TAO. Consecutive losing round trips 3.
- Chain reserve multiple 1000. Minimum stake 0.002 TAO.
- Risk budget 0.01. Stop distance 0.05. Policy `btrs-policy-v3`.
- The chain fee setting is null. The quote fee is used and is not added again. A network fee is not modeled.
- Yield is `not_modeled`. The headline is price P&L after costs.

## Arms

All arms use the same slots, the same eligible set, and the same limits.

- A. BTIS top 3 by score, ties by lifecycle id.
- B. Random 3, drawn uniformly from that slot's eligible set. 1000 draws. Seed 20261206.
- C. Equal weight of every eligible name, cut by the same position cap. This is a capacity-limited benchmark.
- D. Top 3 by TAO reserve.
- E. Top 3 by trailing momentum.
- F. Hold TAO. P&L in TAO is zero. The TAO/USD change over the window is display-only.
- G. Equal-weight buy and hold of the eligible set at the first slot, held for one horizon. Optional.

A refusal inside an arm counts in that arm.

## Primary metric and pass rule

The primary metric is the mean net TAO return on deployed TAO for a round trip, after slippage, fees, delay, and the limits above. Comparison is paired on the same slots.

Uncertainty of the mean excess uses the block resample in `app.backtesting.montecarlo.resample`, because horizons overlap in calendar time. The empirical p-value is the share of random-3 draw means at or above the BTIS mean.

All of the following are required. Missing one is FAIL, except where the row says INSUFFICIENT. INSUFFICIENT is not a pass and not a fail.

1. At least 8 non-overlapping decision slots and an eligible set of at least 6 names on every counted slot. Below either number the outcome is INSUFFICIENT.
2. Coverage at least 0.80. Coverage is the share of decision slots with a fill.
3. BTIS mean net return is positive after costs and above cash. Cash P&L in TAO is zero.
4. Empirical p-value against random-3 is at or below 0.05 on the pooled non-holdout folds, and on the holdout fold alone.
5. BTIS mean excess over the random-3 median is larger than the extra-fee stress. The extra fee is 1000000 rao per round trip, the same unit `stress_cost` subtracts.
6. The sign of the excess is positive in at least 0.60 of the folds.
7. The excess stays positive at delay 1, at delay 5, and when the pool-share cap is halved to 0.01.
8. No single regime bucket contributes more than 0.50 of the total excess.
9. The deflated Sharpe probability is at least 0.95. If there are fewer than 8 round trips, the outcome is INSUFFICIENT.

## Regime

The TAO/USD label uses only prices available at the decision. Lookback return above 0.02 is `up`. Below -0.02 is `down`. Otherwise `flat`. If the TAO/USD series is missing, the regime check is not available and the outcome is pending.

## Trials

The primary specification is one trial. Delay 0, delay 5, and the halved pool-share cap are three more trials. Each is written to the trial registry with its config hash before its result is read. The holdout is not a trial that chooses a variant.

A report that omits a variant present in the registry is rejected.

## Noise check

On a fixture whose scores are independent of the after-cost return, the share of seeds that produce PASS is at or below 0.05 plus a tolerance of 0.03, measured across 200 seeds. That cap is 0.08.

## Forward validation

Forward validation is pending. The minimum forward period before a conclusion is 30 days. Forward results are reported separately and are not merged with historical results.

## What a result means

PASS, FAIL, or INSUFFICIENT is a research record. It does not approve a strategy, validate a signal, or arm an account.
