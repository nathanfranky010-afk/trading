# X traders and GitHub repos — BTIS findings — 2026-12-06

Source: the 2026-12-06 research note on X trading accounts and the public GitHub repos linked from them. This file records what BTIS uses from that note. It is not a strategy approval. `execution_enabled` stays false. Nothing here posts to X.

Licenses, checked in the note and not re-checked against a later commit:

| Repo | License in the note | What BTIS did |
| --- | --- | --- |
| unconst/DynamicBot | none | Reimplemented the yield idea. Did not copy the repo. |
| unconst/SigmaZero | none | Did not copy the repo. Did not copy the window bug. |
| taostat/ts-sdk | MIT | Reimplemented one slippage baseline. Did not vendor the SDK. |
| taostats-json-data | none | Did not vendor `exchange-addresses.json` or `weight-copiers.json`. |
| awesome-taostats-api-examples | MIT | Not used. |
| chainwake | MIT | Not used. The note describes it as a watcher, not one of the four items below. |

## 1. Emission yield is an extra arm

DynamicBot ranks a subnet with `tao_in_emission / price`, then a preference multiplier. The note says the repo stakes for real and has no tests. BTIS uses only the ratio, as arm H in the ranking harness. The primary score stays `btas-score-pctrank-v1`. The addendum is `docs/research/ranking-edge-preregistration-v1-addendum-2026-12-06.md`, written before a warehouse run of this arm.

SigmaZero's lagged window is a reasonable shape. The note flags an implementation that divides the second stored price by the first (`ps[1] / ps[0]`) and treats that as the window return. BTIS uses the first price and the last price. A path of three prices is not scored off the middle print.

## 2. One slippage baseline

ts-sdk, MIT, prices an AMM fill that includes pending emission. The note says stake slippage is measured against a 1:1 TAO-to-alpha ideal and unstake slippage against spot. Those are different baselines. BTIS measures both stake and unstake against spot. The existing impact model stays `price_impact = tao_slippage / size` in `app/analytics/liquidity.py`. The cross-check reports both numbers and does not add them. A quote that already includes slippage is not charged a second time.

## 3. Address labels are data

On 6 Dec 2026, Whale Alert posts described several large BTC moves as Binance to an unknown new wallet. Later write-ups (TokenPost, EconoTimes) described the same moves as Binance moving coins between its own wallets. A destination with no label is not evidence of a sale.

BTIS tags a transfer as `internal_cold` when both addresses share an owner, `exchange` when a labeled exchange address touches a different owner or an unlabeled address, and `unknown` when neither side is labeled. The label file ships empty. The taostats JSON lists have no license in the note, so those addresses are not copied. Labels do not change scores, the shortlist, or execution.

## 4. Outside claims stay off the shortlist

`@WhaleNewsDaily` has no GitHub in the note. About 4 percent of 510 posts from 4 Sep through 6 Dec 2026 were whale or on-chain items. A spot check of 13 claims was 4 accurate, 1 partial, 2 false or rumor, 3 unchecked, and 3 failed forecasts. Accurate items restated public stories late. The handle is excluded. A later hit rate does not lift that exclusion.

Any other handle can be logged by hand: source, claim, asset or subnet, direction, horizon, and the time of the claim. A later return marks the claim hit or miss. The shortlist does not use a source until that source has at least 20 resolved claims and a hit rate of at least 0.55, and even then this change does not reorder the shortlist. Reading X is manual. This repo does not post.
