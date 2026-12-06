# Ranking-edge pre-registration addendum — 2026-12-06

Written before any warehouse run that includes arm H. This addendum does not replace `ranking-edge-preregistration-v1.md` and does not change its pass rule. Arm A stays top 3 by `btas-score-pctrank-v1`. The sha256 of this file is stored on the report as `addendum_sha256`.

This is not a measured BTIS result and it is not a strategy approval. `execution_enabled` stays false.

## Arm H — emission yield

- Score for a name: `tao_in_emission / price`, both in rao, price the subnet spot at the decision.
- A missing emission or a missing or non-positive price is unobserved. Unobserved names sort last. They are not scored as zero.
- The arm's reported value is the mean net TAO of that slot's top 3 by this score, on the same after-cost nets as arm A. The field is `emission_yield_rao`. It is null when no slot supplied a yield.
- The return window, when a yield is built from a price path, uses the price at the start of the window and the price at the end. It does not use the first two prices inside the window.
- Arm H is registered as trial `emission-yield` so a report cannot drop it. It is not one of the four trials inside the deflated Sharpe (`n_trials` stays 4). It does not choose the shortlist and it does not change PASS, FAIL, or INSUFFICIENT.

## Outside-signal hit rate

A source can be marked as having passed only when all of the following hold. Passing does not put the source on the shortlist by itself. The shortlist order stays the pinned score.

- At least 20 resolved claims.
- Hits divided by resolved claims at least 0.55.
- The handle is not `@WhaleNewsDaily`. That source stays excluded.

A claim is a hit when an `up` call is followed by a positive later return, a `down` call by a negative later return, or a `flat` call by a zero later return. The later return is in rao. An unobserved later return stays unresolved and does not count.

## Slippage baseline

The paper-fill cross-check measures stake and unstake against the spot price. It does not measure stake against a 1:1 TAO-to-alpha ideal. It does not replace `price_impact` and it is not added on top of a quote that already includes slippage.
