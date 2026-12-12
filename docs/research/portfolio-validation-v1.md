# Purged portfolio validation v1

**Question:** does a frozen combination of factors beat a simpler rule on later observations, after executable costs? This is an offline research experiment, not a promotion gate. Development and final evaluation have separate inputs and commands. No worker settings, database, wallet or network provider are required.

## Reproduce the synthetic experiment

From the repository root with the project Python environment. A new run directory preserves earlier results.

```sh
run=$(mktemp -d)
python -m tests.fixtures.market.portfolio_validation development > "$run/development.json"
python -m tests.fixtures.market.portfolio_validation policy > "$run/policy.json"
python -m app.workers.backtest validation-freeze "$run/development.json" \
  --policy "$run/policy.json" --fold-slots 12 --embargo-slots 1 --holdout-slots 54 --manifest "$run/manifest.json"
# The freeze does not take a holdout file. Only now generate or open the later observations.
python -m tests.fixtures.market.portfolio_validation holdout > "$run/holdout.json"
python -m app.workers.backtest validation-holdout "$run/manifest.json" "$run/development.json" "$run/holdout.json"
```

The [archive contract](./quant-analytics-v1.md) and [research policy](./adaptive-portfolio-v1.md) are unchanged. In both archive parts, `calibration_from` is the first development test-fold start and `test_from` the reserved final start. Development ends one stride before `test_from`; the later file must start at `test_from` and end at the frozen last block. Network, schema, revision, data kind and study spec must match. Future entity evidence cannot be backdated into development. The synthetic example declares 140 development pins and 54 final pins (blocks 2400–2930). An observational experiment needs genuinely unseen data, not a previously inspected file relabeled as a holdout.

The manifest contains the normalized development hash, source hash of all application Python (including uncommitted code), runtime/dependency versions, policy hash and contents, split boundaries, all trial parameters and records, frozen comparators and stress scenarios. The result adds the actual holdout hash and manifest digest. Outputs are published atomically without replacement; a repeat on the same manifest refuses before opening the holdout. On POSIX the scorer locks that manifest during unblinding. The digests detect accidental changes, not deliberate forgery. Copying a manifest, changing folders or conducting other experiments cannot be prevented locally: keep an external experiment register for any market-performance claim.

## Decision clock and splits

- Each training book starts with the approved cash and advances chronologically. At each expanding fold select the eligible rule with the highest terminal **net liquidation P&L**, not the best trade or most fills. Ties retain the predeclared order. Require a complete grid, known marks and at least one fill. Keep losses, missing-data runs and zero-fill trials in the manifest. A least-bad result is not a recommendation.
- At test start `B`, let `s` be the grid stride, `L` the maximum trailing feature/risk lookback, and `E` the embargo in slots. The last permissible training outcome is `B − (L + E + 1) × s`; the earliest test feature is at `B − L × s`. Training positions are marked on their own last pin, not labeled with a later sale. The tuned rules use `L = max(2 × feature_window + 1, risk_lookback)`. Final selection also protects the native comparator’s 25 prior closes. Previously published source reputations and wallet hypotheses are point-in-time inputs, not retrained labels.
- Each development test fold starts a fresh ledger. All eight candidate results are retained, but the walk-forward result is the candidate chosen **before** that fold. Do not concatenate terminal marks as if trades carried across folds. The final training cut excludes the protected history; no development validation outcome enters the final protected window. With no evaluable walk-forward fold or no eligible final fit, selection is `null`. In that case two-of-four combined and regime arms remain preset descriptive comparators, not winners.
- Only after freezing do we combine past context with later observations to warm up features. All final books start at the same block with the same cash. Orders decided on one pin can only fill at their fixed size on their scheduled later pin. Any grid gap or unpriced held position withholds complete-path statistics. Lots remain open if they cannot actually sell. There is no random time-series shuffle in selection or ordinary evaluation.

## Strategies and costs

The grid is the four thresholds (one to four votes), with and without a confirming uptrend and non-high known volatility. Votes are positive trailing momentum, positive flow share, positive reserve growth, and relative strength strictly above the peer median. Missing factors do not cast votes or mandate a sale. For ties between investable lifecycles, prefer more confirming factors then the lower lifecycle ID. Sizing and protective exits share the [quote-backed replay](../../app/backtesting/adaptive_portfolio.py).

Fixed comparisons are cash, a passive single lot, the existing [BTSS momentum rule](../../app/strategy/momentum.py), the previous adaptive research strategy, each of the four individual factors, and the two combined families at the frozen threshold. Native momentum uses its unchanged default EMA/volume/flow rule on 26 consecutive archived spot closes and classified trade-volume bars. It is not a claim to reproduce a deployed worker’s candle stream. Passive buy-and-hold picks the lowest visible lifecycle at the first decision, attempts one admissible allocation and never rotates or forces a sale. Its unallocated cash remains cash; this is a policy-sized baseline, not an all-in portfolio.

All arms use the same [runtime settlement adapter](../../app/backtesting/execution/archived_quote.py): pinned, fresh receipts for the exact lifecycle, side and input size. Swap fees, observed slippage and impact are already in runtime outputs. Report buy fees in TAO rao and sell fees in alpha rao **by lifecycle**; do not sum distinct alpha assets. BUY evidence includes the full same-pin reverse quote. The input-minus-reverse-output wedge is an observable all-in round-trip cost, not a separately measured order-book spread.

The nominal account pays each explicit non-swap fee once. Two preregistered one-change sensitivities reprice the frozen rule: a two-slot rather than one-slot delay, and an additional adverse 25 basis points on **each** executed side. The latter debits `ceil(buy_input × 25 / 10000)` TAO rao or reduces sale output by `ceil(sell_output × 25 / 10000)` TAO rao; it affects marks, sizing, stress and future decisions. Do not book it as an observed fee. Pending orders cannot be duplicated while waiting; missing the due pin expires rather than resizes or delays the trade. Historical quotes cannot reconstruct queue position, inclusion, or later pool states affected by our hypothetical trades.

## Reading a result

- Terminal portfolio P&L includes full net liquidation of open lots. Realized expectancy, profit factor, win rate and average win/loss use closed lots only. No losses means undefined profit factor; no trades means undefined trade expectancy. Monetary averages labeled `floor` round down to native integer rao. Turnover is executed TAO notional divided by mean observed equity. Drawdown, turnover and return inference require a complete path. Read the fills, refusals, open lots and pending decisions alongside the totals.
- The seeded 95% moving-block percentile intervals use 999 draws of contiguous three-slot blocks with replacement, requiring at least eight block lengths. They estimate mean net P&L per grid transition, not annual profit. The trade-expectancy interval resamples close counts together with realized P&L, requires at least eight closures and no zero-denominator draw. Paired comparisons resample the **same dates** for selected and comparator arms; identical paths have exactly zero incremental P&L. Intervals are conditional on this archive, block length and frozen choice, not simultaneous family-wise bounds.
- Sharpe and Sortino are unannualized three-slot ratios against zero TAO cash return. They require at least 16 nonoverlapping return blocks, two gains and two losses, and no large lag-one autocorrelation (`abs(rho) > 2/sqrt(n)`). These are support checks, not proof of independence. A final partial return block is not used in ratios.
- [Deflated Sharpe](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf) is a **development-only** diagnostic using selected block returns, skew, non-excess kurtosis, observed trial Sharpe dispersion and the number of registered trials. Withhold it if the series or dispersion cannot support it. Correlated strategies and unknown trials performed outside this experiment limit interpretation.
- The [probability of backtest overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) diagnostic uses four contiguous slices and all six symmetric in/out combinations on development data only. Rank by the actual integer net-P&L objective; ties choose the first registered candidate and out-of-sample ranks use midranks. All observations, including a remainder, participate. Identical P&L paths get one vote in the diagnostic, not extra weight; all attempted configurations remain registered. Require at least four distinct aligned nonflat paths and 16 changes. Six splits are coarse: a measured zero is not zero probability of overfitting in markets.
- Attribution by strategy, netuid/lifecycle and regime uses the **entry decision**, not a regime assigned after exit. Descriptive factor attribution splits each lot’s P&L equally across its active entry factors, distributing leftover integer rao deterministically. Nondecomposed rules get a separate bucket. Each dimension separately sums to terminal P&L when known; never add dimensions together. Fold/regime/subnet observations with no exposure are absent, not evidence of flat performance. Single-factor and paired comparisons test incremental value more directly than this accounting allocation.

## Recorded synthetic holdout

The first two development folds selected one-of-four; the next five selected three-of-four. The final expanding fit froze three-of-four before the later archive was generated. The final training mark was block 2130, the earliest permitted final feature was at 2150, and the final decisions spanned 2400–2930. The frozen manifest SHA-256 was `d12701b6edc3e908b1883b939ef1d317b0ae72be498d5c2b306e8fab011b093a`; the normalized holdout SHA-256 was `3d0a895c540438a4b4b6ba5d0240012ea8085b6c28d6ba77348f1f5be5539fa7`. All books started with 100 TAO. Results below are TAO rao.

| Arm or one-change scenario | Terminal net P&L | Maximum drawdown | Closed lots |
| --- | ---: | ---: | ---: |
| Selected combined; flow-only; liquidity-only (each) | 470,568,562 | 24,333,461 | 3 |
| Regime-conditioned combination | 394,158,715 | 23,860,919 | 3 |
| Momentum factor only | 360,841,082 | 34,181,702 | 3 |
| Existing adaptive strategy | 336,264,177 | 31,432,562 | 3 |
| Relative strength only | 332,371,409 | 43,695,740 | 3 |
| Passive single lot | 160,556,467 | 134,265,916 | 0 |
| Native BTSS momentum; cash (each) | 0 | 0 | 0 |
| Selected rule, two-slot delay | 326,832,041 | 31,432,562 | 3 |
| Selected rule, extra 25 bps per side | 337,890,767 | 21,959,507 | 3 |

The flow-only and liquidity-only books matched the selected rule at **every** final mark: both paired 95% excess intervals were exactly [0, 0] rao per slot. The selected book closed three winning lots and kept one open. Its realized P&L was 336,795,767 rao; the observed mean per closed lot was 112,265,255 rao rounded down. No losing lot means no finite profit factor, and three closures do not support a trade-expectancy confidence interval. Eight attempted development configurations yielded only five distinct P&L paths. DSR was withheld; none of six diagnostic splits put the in-sample winner below the out-of-sample median. None of these synthetic results establishes a tradable market edge.

These commands neither modify the paper worker nor resolve the earlier paper-account concurrency and valuation findings. No database migration, production configuration, live execution or strategy promotion is part of this study.
