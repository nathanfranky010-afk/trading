# BTAS readiness audit

Diagnostic only. No calculation, configuration, checkpoint, or database row was changed. Measurements are read-only queries against `btis_test` on 2026-11-22. Production `btis` was not opened. `sim_swap_*` was not called. `execution_enabled` stays false.

## 1. Historical coverage

Stored blocks are 9,549,351–9,555,569: 6,219 rows, zero block-number gaps. The first block time is 2026-11-20 12:34 America/New_York. The last is 2026-11-21 09:17:36. Spec 492 covers 9,549,351–9,549,409 (59 blocks). Spec 493 covers 9,549,410–9,555,569 (6,160 blocks). Both specs are in the supported set. No unsupported spec is stored.

`live_blocks` is checkpointed at 9,555,569, spec 493, updated 2026-11-21 09:18:17 America/New_York. The collector is not running. Trades, candles, flows, whales, anomalies, market overview, and subnet analysis are checkpointed at the same block. There is no checkpoint for regimes, correlations, scores, or liquidity.

Closed 5-minute spot buckets with a price: **247**, from 12:35 through 09:10 the next morning. Successive bucket starts are 5 minutes apart except one step of 10 minutes: **12:40 then 12:50**. The 12:45 bucket has blocks and has no candle row. Those blocks are spec 492 (4 blocks, through 9,549,409 at 12:45:36) and spec 493 (21 blocks, from 9,549,410). `_closed_buckets` drops a bucket whose blocks do not all share one spec (`app/analytics/pipeline.py`). That is one excluded bucket, not 42 missing blocks.

The score and regime gate is `_buckets("24h") + 1` = 288 + 1 = **289** closed 5-minute buckets (`app/config/settings.py`, `app/analytics/pipeline.py` `_short`). 289 − 247 = **42**. Forty-two buckets are 210 minutes. The stored span is about 20 hours 35 minutes of closed buckets plus the one mixed-spec exclusion. The deficiency is unfinished collection, not a hole of 42 buckets inside the chain.

Reaching 289 requires about 3.5 hours of additional finalized blocks collected forward from 9,555,569, then the existing analytics pipeline. A backfill before 9,549,351 can add history only after the parent hash is checked. It is not required to close a 42-bucket gap, because that gap is not a gap in the stored chain. The mixed-spec bucket stays excluded. The 289 minimum stays as it is. Regime and score checkpoints are created only when that pass stores rows.

## 2. Extreme Z-scores

The displayed **−204.15** is lifecycle 16 (netuid 15, ORO), bucket 2026-11-21 08:00 America/New_York, status open, stored value `−204.1475113283358367096612489`. The displayed **−97.57** is the same lifecycle at 2026-11-20 20:30, stored value `−97.57001464045838832555477613`. The page rounds with `decimal()`, two places.

Both rows were rebuilt by `restabilize_open_returns` after the standard-deviation floor. Each has `evidence.points = 31` and a return. They are not leftovers from before the floor. The floor is `0.00001`. This window’s population standard deviation is `0.00001034355747264435772183442257`, which is above it, so the row stays open.

Recomputed from the 32 stored 5-minute closes ending at 08:00 (30 prior returns plus the scored return):

| Quantity | Value |
| --- | --- |
| Scored close-to-close return | `−0.002086245776429732445205678891` (−0.2086%) |
| Mean of the prior 30 returns | `0.00002536573989222436923560306771` |
| Population standard deviation | `0.00001034355747264435772183442257` |
| `(current − mean) / std` | `−204.1475113283358367096612489` |

The recomputed Z-score matches the stored value exactly. None of the 32 closes is repeated. The prior returns are all non-zero and lie between about −0.0013% and +0.0044%. The arithmetic is the documented prior-window population Z-score. The score is large because a 21 basis-point move is being divided by a baseline deviation of about 1.03 basis points. Eleven open rows are still at or below −100, including one near −10,724 on a −58% move. Those rows keep their provenance. This audit does not delete, cap, or supersede them.

Every open anomaly (313) and every superseded anomaly (57) has `evidence.return`. The subnet 16 page renders the −204.15 return string. The word **withheld** on that page is three NULL capital-flow cells, from `text(None)` and `tao(None)`. It is not the anomaly return. A missing `evidence.return` is the only way the anomaly return cell says withheld.

A robust companion, already implemented and not wired to this detector, is the MAD score in `app/processing/anomalies.py`. It returns NULL when the median absolute deviation is zero. Publishing the return in basis points and the baseline standard deviation beside the Z-score makes the same row readable without changing the stored Z-score.

## 3. Liquidity configuration

| Setting | Value | Who reads it |
| --- | --- | --- |
| `quotes.sizes_tao` | `[1, 10, 100, 1000]` | BTBS order size. `app/backtesting/runner.py` rejects any other size. |
| `btas.quote_sizes_tao` | `[]` | BTAS quote publication. An empty list stores nothing (`app/analytics/liquidity.py`). |

`tests/test_config.py` locks both values. They are intentionally different today. The order-size list is the authoritative list for a simulated order. The BTAS list is the authoritative list for what the quote job is allowed to request. With the BTAS list empty, no quote job runs.

`btis.liquidity_estimates` has **0** rows. There is no `analytics_liquidity` checkpoint. Impact for a quote is `tao_slippage / size` from `sim_swap_tao_for_alpha` or `sim_swap_alpha_for_tao` (`docs/MARKET_CALCULATIONS.md`, `app/analytics/liquidity.py`). No constant-product formula is involved. This audit did not call the runtime, so historical archive availability of `sim_swap_*` at block 9,555,569 is still unverified. The earlier compatibility note records the same gap.

The consistent configuration, after approval, is `btas.quote_sizes_tao: [1, 10, 100, 1000]`, the same integers as `quotes.sizes_tao`. A checkpoint may be written only after at least one `liquidity_estimates` row is stored from a runtime quote. A failed or missing quote stays absent, not zero.

## 4. Whales on the selected subnet

The recent dashboard request was lifecycle **16** (ORO, netuid 15). That lifecycle has **0** whale rows.

Its classified alpha buys and sells: 68. The largest is 19.96 TAO. The TAO reserve reaches 13,358.85 TAO, so 1% of reserve is about 133.6 TAO. None of the 68 trades reaches 1,000 TAO or 1% of reserve.

The 99th-percentile test uses the prior sizes on that lifecycle and starts only after 30 prior trades (`MIN_PERCENTILE_HISTORY`). Replaying the 68 stored sizes with that rule produces **0** hits. After the sample fills, the cutoff is the top of the prior sizes (`ceil(0.99 × n)`). No later trade is at least that large.

Price impact cannot qualify a trade. All 10,537 alpha buys and sells have `price_impact` NULL. The column is never written by the stake classifier. The documented impact is the runtime quote’s slippage divided by size, and no quote is stored.

The 31 absolute-size whale rows are balance transfers. Every one has `lifecycle_id` NULL, so a subnet filter hides them. Percentile whales exist on 39 other lifecycles (119 rows). Reserve-fraction whales exist on 24 lifecycles (174 rows). Subnet 16 is empty because its trades are small relative to its reserve and none of them clears the 99th percentile of its own history.

No threshold change is supported by this subnet’s history. Lowering 1,000 TAO or 1% would label ordinary ORO trades as whales. The useful addition, after quotes exist, is the already configured 0.02 impact test on a stored runtime impact.

## 5. BTSS and BTBS

BTSS `pool_context` (`app/strategy/publish.py`) builds a point-in-time pool from the latest snapshot at or before the block, with spot NULL when the snapshot has no spot. It passes `features=()` and `quotes=()`. Strategies that require fresh quotes, a regime label, or a score do not receive those inputs. Missing inputs block the strategy (`app/strategy/eligibility.py`, `app/strategy/liquidity.py`). They are not turned into a signal. There are still no regime or score rows, so those strategies stay blocked until the 289-bucket pass stores them.

BTBS settles a simulated order only from a stored `liquidity_estimates` row at the decision block and the exact size (`app/backtesting/execution/runtime_quote.py`). With zero quote rows, a run has no execution price. The runner keeps `execution_enabled` false and rejects an order size outside `quotes.sizes_tao`. The backtest clock can see stored features. It also passes `quotes=()`.

Neither consumer can treat the current warehouse as a complete research input for liquidity, regime, or score. Spot, candles, flows, and classified trades are stored and are usable as historical datasets. Incomplete quote, regime, and score inputs stay absent.

## Proposed changes, after approval

1. Collect finalized blocks forward on `btis_test` until closed 5-minute buckets reach at least 289, then run the existing analytics pipeline. Do not lower 289. Do not invent the 12:45 candle.
2. Keep every stored Z-score. Show the return in basis points and the baseline standard deviation on the anomaly row. Add a regression that the lifecycle-16 window reproduces `−204.1475113283358367096612489` and that a standard deviation below `0.00001` stores nothing. The existing near-flat test stays.
3. Set `btas.quote_sizes_tao` to `[1, 10, 100, 1000]` only after one read-only `sim_swap_tao_for_alpha` of 1 TAO at a stored spec-493 height succeeds and is compared with `size * 33 // 65535`. Then store quotes through `app/analytics/liquidity.py`. Write `analytics_liquidity` only when a row is stored.
4. Leave whale thresholds unchanged. Document subnet 16 as below every live threshold. Wire price impact only from stored quote slippage.
5. Keep BTSS and BTBS fail-closed until regimes, scores, and quotes exist. Do not fill features or quotes with zeros.

## Acceptance criteria

1. Closed 5-minute spot buckets are at least 289, block numbers in the collected span have no gap, and the 12:45 mixed-spec bucket still has no candle.
2. `analytics_regimes` and `analytics_scores` exist only after that pipeline pass stores rows. Their status is not forced to processed while the bucket count is below 289.
3. The lifecycle-16 08:00 Z-score remains `−204.1475113283358367096612489`, and its displayed return matches `−0.002086245776429732445205678891`. A window with prior standard deviation below `0.00001` still stores no open Z-score.
4. `btas.quote_sizes_tao` stays empty until the runtime probe is approved. After approval, `liquidity_estimates` contains only runtime integers, and the liquidity checkpoint’s block is a block that has a stored quote.
5. Lifecycle 16 still has no whale row while its trades stay under 1,000 TAO, under 1% of reserve, and under the 99th percentile of the prior 30 or more sizes. Transfer whales stay visible only in the all-subnet view.
6. A BTSS evaluation with no quote and no regime stores no buy or sell signal. A BTBS run with no stored quote does not invent a fill. `execution_enabled` remains false.

## Files a later change would touch

| Change | Files |
| --- | --- |
| Basis-point return and baseline deviation on the anomaly table | `app/api/dashboard.py`, `tests/test_anomalies.py` |
| Quote-size unification and the quote pass | `config/base.yaml`, `app/analytics/liquidity.py`, a caller in the analytics worker, `tests/test_config.py` |
| Collection and the 289-bucket pipeline run | existing `app.workers` commands, no new formula |
| Whale impact from stored slippage | `app/analytics/pipeline.py`, after quotes exist |
