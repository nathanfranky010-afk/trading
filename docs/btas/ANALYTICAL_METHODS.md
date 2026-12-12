# Analytical methods

Phase 01 names which formulas already exist and which are still unspecified. Unspecified formulas are not given stand-in equations here.

The optional [quantitative analytics research study](../research/quant-analytics-v1.md) defines its own versioned methods and chronological comparisons; it does not change the published BTAS formulas below.

## Already specified in BTIS

These stay the source of truth. BTAS calls the existing functions.

| Topic | Version or location | Rule |
| --- | --- | --- |
| Buy and sell | `stake-event-spec491-v1` | Fee `33/65535` integer division. Root is not an AMM trade. Fee 0 beside a stake-move event is a transfer |
| Execution price | `MARKET_CALCULATIONS.md` | `(tao_component * 1_000_000_000) // alpha_gross` |
| Spot candles | same | OHLC of `spot_price_rao` inside the UTC bucket |
| Execution candles and VWAP | same | Trades only. NULL when the bucket has no execution alpha |
| Capital flow | `capital-flow-spec491-v1` | User buy is sum of buy `tao_net`. User sell is sum of sell `tao_gross`. Residual is reserve delta minus user net |
| Relative strength | same | NULL when any open AMM lifecycle in the universe was not scanned, or when total net flow is 0 |
| SMA | `features-spec491-v1` | Mean of the last `length` closes. NULL before warm-up |
| Simple return | same | Percent change against the previous close |
| Anomaly z-score and MAD | anomaly settings | z-score of the current return against the previous 30 returns (`prior_zscore`). NULL on a short window, any NULL, a zero scale, or fewer than `min_active_returns` (10) non-zero prior returns |
| Log return | `btas-regime-v2` | `ln(C_t / C_(t-1))` of 5m spot closes. NULL when either close is missing or not positive |
| Opportunity score | `btas-score-pctrank-v1` | `SCORING_MODEL.md` and `METHODS_PROPOSAL.md` section 3 |
| Pearson and Spearman | `btas-correlation-v2` | Simple returns of spot closes aligned by bucket. Windows 24h on 5m, 7d and 30d on 1h. NULL below `max(30, ceil(0.8 * n_expected))` pairs, below `ceil(0.2 * n_expected)` non-zero returns on either side, or at zero variance. The reason is in `evidence` |
| Regime labels | `btas-regime-v2` | `t = G / (sigma * sqrt(k))` on 24h of 5m log returns, rules in `METHODS_PROPOSAL.md` section 5. `confidence` stays NULL: `t` is a trend statistic, not a probability |
| Pool reserves | dynamic info | `tao_in`, `alpha_in`, `alpha_out` are reserves and outstanding alpha, not injections. Injections are `*_emission` |

## Specified by the mission, method still open

The mission requires these results. The calculation is not approved yet, so no phase may invent one in code.

| Result | Open point |
| --- | --- |
| Realized volatility, momentum beyond flow momentum | No window, annualization, or return definition |
| Trend, breakout, support and resistance | No explicit method |
| Flow acceleration baselines and liquidity normalization | Flow momentum and acceleration already exist as differences of `user_net_tao_rao`. A historical baseline and a reserve divisor are not specified |
| Fundamentals beyond chain emission | The score uses `tao_in_emission_rao` only. No vendor is approved. Taostats has no key |

## Phase 04 indicators

SMA uses the mean above, with `parameter_set` `{"length": n}`. VWAP uses the execution ratio for that finished bucket only. A bucket whose end is after the as-of time is not written.

`btas-indicators-v1` reads stored 5-minute `spot_state` candles. Open is the first spot in the bucket, high and low are the max and min, and close is the last. A missing bucket is not stored as zero. The next bar starts a new warm-up. A NULL close does the same.

| Indicator | Formula | First value |
| --- | --- | --- |
| EMA(n) | `a = 2/(n+1)`, `EMA_t = a*P_t + (1-a)*EMA_{t-1}`, seeded with the SMA of the first n closes | bar n. Lengths 12, 26, and 50 |
| RSI(14) | Wilder average gain and loss. `RSI = 100 - 100/(1+RS)`. Zero loss is 100. Zero gain and zero loss is NULL | bar 15 |
| MACD(12,26,9) | line = EMA12 − EMA26, signal = EMA9 of the line, histogram = line − signal | after both EMAs and the signal warm-up |
| Bollinger(20, 2) | middle = SMA20. Bands are middle ± 2 times the population standard deviation | bar 20 |
| ATR(14) | true range is `max(high-low, abs(high-prev_close), abs(low-prev_close))`, then Wilder over 14. The first bar of a run uses high − low | bar 14 |

`as_of_block` is the last stored block inside the bucket. `method_version` is `btas-indicators-v1`. `GET /v1/indicators` reads these rows after the `analytics_indicators` checkpoint exists.

## Phase 03 rows

`btas-market-v1` publishes a window only when one full bucket fits inside the stored block-time span. The bucket is the last epoch-aligned interval of that length. Inputs use blocks at or before the last block inside the bucket.

Aggregate liquidity is the sum of TAO reserves for `alpha_amm` lifecycles open at that block. Root is left out. If any included lifecycle has no reserve, the sum is NULL. Concentration, volatility, TAO/USD return, advancing and declining counts, executed volume, and net flow stay NULL: the warehouse has no classified trades or TAO/USD rows, and those counts have no approved equation beyond this reserve sum.

A subnet snapshot copies the latest spot and reserves at or before the as-of block. Age is `as_of_block - registered_at_block`. Drawdown, fundamentals, and executed volume stay NULL.

## Windows

Supported names: `5m`, `15m`, `1h`, `4h`, `24h`, `7d`, `30d`. Bucket floors match the BTIS epoch-aligned durations, including 30 days as `30 * 86400` seconds. On 2026-11-19 the warehouse had 41 minutes and 24 seconds of blocks, so only a 5-minute window can contain more than one closed bucket. Longer windows publish nothing until coverage exists.

## Point-in-time rule

A value at block N uses rows with `block_number <= N` and candles whose bucket has closed by N. Warm-up shortfalls are NULL. Future rows must not move a past score. That is the same rule as `feature_view`.
