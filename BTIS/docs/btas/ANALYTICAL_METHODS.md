# Analytical methods

Phase 01 names which formulas already exist and which are still unspecified. Unspecified formulas are not given stand-in equations here.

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
| Anomaly z-score and MAD | anomaly settings | NULL below 30 points, on any NULL, or when the scale is 0 |
| Pool reserves | dynamic info | `tao_in`, `alpha_in`, `alpha_out` are reserves and outstanding alpha, not injections. Injections are `*_emission` |

## Specified by the mission, method still open

The mission requires these results. The calculation is not approved yet, so no phase may invent one in code.

| Result | Open point |
| --- | --- |
| EMA, RSI, MACD, Bollinger, ATR | Named in BTIS and stored as NULL with `*_undefined`. No formula in `MARKET_CALCULATIONS.md` |
| Realized volatility, momentum beyond flow momentum | No window, annualization, or return definition |
| Trend, breakout, support and resistance | No explicit method |
| Flow acceleration baselines and liquidity normalization | Flow momentum and acceleration already exist as differences of `user_net_tao_rao`. A historical baseline and a reserve divisor are not specified |
| Pearson and Spearman | Input is aligned returns, not price levels. Minimum observations and the missing-pair policy are not chosen |
| Regime labels | The label set is fixed in `DATA_CONTRACTS.md`. The numeric rules that choose a label are not |
| Factor scores inside the 0–100 weight formula | The weight table is specified in `SCORING_MODEL.md`. Robust normalization and outlier handling are not |
| Fundamentals | Only values with a recorded source. No vendor is approved. Taostats has no key |

## Phase 04 indicators

SMA uses the mean above, with `parameter_set` `{"length": n}`. VWAP uses the execution ratio for that finished bucket only. A bucket whose end is after the as-of time is not written. EMA, RSI, MACD, the three Bollinger fields, and ATR are written as NULL with `inputs_ready` false.

## Phase 03 rows

`btas-market-v1` publishes a window only when one full bucket fits inside the stored block-time span. The bucket is the last epoch-aligned interval of that length. Inputs use blocks at or before the last block inside the bucket.

Aggregate liquidity is the sum of TAO reserves for `alpha_amm` lifecycles open at that block. Root is left out. If any included lifecycle has no reserve, the sum is NULL. Concentration, volatility, TAO/USD return, advancing and declining counts, executed volume, and net flow stay NULL: the warehouse has no classified trades or TAO/USD rows, and those counts have no approved equation beyond this reserve sum.

A subnet snapshot copies the latest spot and reserves at or before the as-of block. Age is `as_of_block - registered_at_block`. Drawdown, fundamentals, and executed volume stay NULL.

## Windows

Supported names: `5m`, `15m`, `1h`, `4h`, `24h`, `7d`, `30d`. Bucket floors match the BTIS epoch-aligned durations, including 30 days as `30 * 86400` seconds. On 2026-11-19 the warehouse had 41 minutes and 24 seconds of blocks, so only a 5-minute window can contain more than one closed bucket. Longer windows publish nothing until coverage exists.

## Point-in-time rule

A value at block N uses rows with `block_number <= N` and candles whose bucket has closed by N. Warm-up shortfalls are NULL. Future rows must not move a past score. That is the same rule as `feature_view`.
