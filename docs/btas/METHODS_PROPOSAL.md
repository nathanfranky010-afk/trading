# BTAS quantitative methods proposal: scores, correlations, regimes

Status: **approved and implemented, 2026-11-20.** Decisions: D1 to D5, D7, and D8 as proposed. D2 uses the chain emission source. D3 uses the TAO reserve only. D6 adds the `evidence` column (migration `0007_correlation_evidence`). D9 is option A plus C. Values marked *proposed* below are now the configured defaults in `config/base.yaml`. A changed parameter creates a new version string, and old rows stay as they are.

Scope: the three dashboard modules that reported `method_not_configured`: rankings and score history, correlations, and regimes. Section 7 records the anomaly defect and its approved fix.

### Implementation notes

These points differ from, or add to, the text below:

- The three passes live in a new module, `app/analytics/derived.py`. `pipeline.py` wires them as `analytics_regimes`, `analytics_correlations`, and `analytics_scores`. Scores wait on the regime, flow, whale, and candle checkpoints.
- The `insufficient_history` age gate is time-based. An as-of bucket is evaluated only when the first stored block time is at or before the start of its lookback window, so the gate uses stored history, not lifecycle age in blocks.
- Cadence is configured as `every_buckets` per window, in 5-minute buckets: 12 (hourly) for scores, regimes, and 24h correlations, and 288 (daily) for 7d and 30d correlations. This matches section 4.2 and 3.6.
- The anomaly active-return minimum (option C) is `anomalies.min_active_returns: 10` of the 30 prior returns. The proposal named option C without a number, so this default is an implementation choice and is configurable.
- Anomaly rows written before this change keep their stored parameters. New rows carry `"baseline": "prior"` and `min_active_returns` in their parameter set.

## 1. What the data supports today

Measured on `btis_test` on 2026-11-20, after the 3-hour collect.

| Input | Table | Coverage |
| --- | --- | --- |
| Blocks | `blocks` | 902 contiguous blocks, 9,547,568 to 9,548,469, 3 hours 0 minutes, spec 492 |
| Lifecycles | `subnet_lifecycles` | 128 `alpha_amm`, 1 root. None ended |
| Spot per block | `subnet_pool_snapshots.spot_price_rao` | 116,358 rows for 129 lifecycles, every block. 24.7% of block-to-block changes are non-zero |
| TAO reserve per block | `subnet_pool_snapshots.tao_reserve_rao` | Same rows. Latest reserve over `alpha_amm`: min 87 TAO, 10th percentile 509, median 6,360, 90th percentile 35,745, max 195,850 |
| Emission per block | `subnet_pool_snapshots.tao_in_emission_rao` | Every row. At the last block, 99 of 129 lifecycles have a positive value |
| Spot candles | `market_candles` `spot_state` | 5m: 35 buckets x 128 lifecycles. 15m: 11. 1h: 2. No 4h or longer interval is built |
| Spot 5m returns | derived from candles | 4,352 returns, and 2,200 (50.6%) are exactly 0. Non-zero returns per lifecycle: min 0, quartiles 9 / 13 / 24, max 34 of 34 |
| Executed trades | `market_transactions` | 703 `alpha_buy` on 66 lifecycles and 1,154 `alpha_sell` on 97 lifecycles. Trades per lifecycle: median 6, 90th percentile 55, max 174 |
| Flows | `capital_flows` | 5m: 4,346 of 4,480 `user_net_tao_rao` observed, 518 non-zero. `relative_strength` observed in 1 bucket only |
| Whale events | `whale_events` | 41 events with a lifecycle (19 `large_buy` and 21 `large_sell` on `reserve_fraction`, 1 `large_buy` on `absolute_tao`). 3 `large_transfer` without a lifecycle |
| Executable quotes | `liquidity_estimates` | 0 rows. `btas.quote_sizes_tao` is empty, and the quote-size conflict is unresolved |
| TAO/USD | `tao_price_history` | 0 rows |
| Chain fundamentals | `subnet_snapshots` | 1 block only: `neuron_count`, `tempo`, `burn_rao` for 129 lifecycles. `registration_cost_rao` and `emission_enabled` are NULL |
| Vendor fundamentals | none | No vendor is approved. Taostats has no key |
| Features | `trading_features` | 0 rows |
| Quality issues | `data_quality_issues` | 243 `fee_identity`, quarantined |

Consequences for method design:

1. **History is short.** With the proposed defaults below (24-hour lookback, 7-day volatility baseline), no score, correlation, or regime row would publish on the current data. It would publish only after a continuous collect of at least 24 hours (scores, 24h correlations), 8 days (regime volatility label), and 30 days (30d correlations). That is the honest outcome, and the dashboard would show `insufficient_history`.
2. **Half of all 5-minute returns are exactly zero.** The spot price only moves when a trade or an emission injection changes the reserves. A long run of zeros is staleness, not calm. Every method below counts *active* (non-zero) returns separately from the observation count.
3. **Liquidity cost, USD, and vendor fundamentals have no data.** They cannot be inputs until their sources exist.

## 2. Shared rules

These apply to all three methods.

### 2.1 Time and look-ahead

- The evaluation grid is closed 5-minute UTC buckets, the same buckets the anomaly pass uses (`_closed_buckets` in `app/analytics/pipeline.py`).
- `as_of_block` is the last block inside the latest closed bucket. Every input has `block_number <= as_of_block`, or a candle or flow bucket that closed at or before that block's time.
- The lookback window of length `L` covers the `n = L / 5m` buckets ending at the as-of bucket. For `L = 24h`, `n = 288`.
- A cross-sectional step (percentiles, the universe, weights) uses only lifecycles and values at the same `as_of_block`. No statistic is fitted on later data and applied backward.
- A row once written is never recomputed with later data under the same version.

### 2.2 Returns

- **Simple return** (already defined, `percent_change`): `r_t = (C_t - C_{t-1}) / C_{t-1}`, where `C` is the spot-state candle close in rao. NULL when either close is NULL, `C_{t-1} = 0`, or the two buckets are not adjacent.
- **Log return** (new formula, needs approval): `g_t = ln(C_t / C_{t-1})`, under the same NULL rules. It is computed with `Decimal.ln()` at 28 significant digits. Log returns are used where returns are summed over time, because they add up exactly: `sum g_t = ln(C_T / C_0)`.
- **Active return**: a return with `r_t != 0`.

### 2.3 Staleness

- **Spot staleness**: the latest `subnet_pool_snapshots` row for the lifecycle must have `as_of_block - block_number <= max_spot_age_blocks`. Proposed: 5 blocks, about 1 minute.
- **Bucket completeness**: a bucket counts only if the collector stored every height in it plus one block on each side, the existing `_closed_buckets` rule. A missing bucket makes its return and flow NULL. It does not make them zero.
- **Price inactivity**: below `min_active_returns` active returns in the window, the lifecycle is treated as stale for that window.

### 2.4 Lifecycles

- Identity is `lifecycle_id`, never `netuid`. A re-registered netuid is a new lifecycle and starts with empty history. Series are never spliced across lifecycles.
- A window that starts before `first_seen_block` (or before `registered_at_block`) is `insufficient_history` for that lifecycle.
- A lifecycle with `ended_block <= as_of_block` is not evaluated at that block. Its earlier rows stay, which avoids survivorship bias in history.
- Root (`market_kind = root`) is never scored, correlated, or given a subnet regime.

### 2.5 Missing data

NULL means not observed, everywhere. No missing value is replaced by 0, by a mean, or by a forward fill. A required NULL input makes the output NULL with a reason code. The reason codes are `insufficient_history`, `stale_spot`, `inactive_price`, `incomplete_scan`, `quality_issue`, `below_min_reserve`, `universe_too_small`, `not_alpha_amm`, and `missing:<factor>`.

An observed zero is different from a missing value. Zero flow in a bucket whose event scan is complete is a real 0. In `capital_flows`, a complete scan is shown by `user_net_tao_rao` being non-NULL.

## 3. Opportunity score (proposed version `btas-score-pctrank-v1`)

The identity and weights are already approved in `SCORING_MODEL.md` and `config/base.yaml`, and they are unchanged:

```
score = sum_k (w_k * f_k) / 100,  w = {capital_flow 25, price_momentum 20, whale_behavior 15,
                                      trading_volume 15, liquidity 10, subnet_fundamentals 10, market_regime 5}
```

Each factor score `f_k` must be in `[0, 100]`. This proposal defines how a raw measurement becomes `f_k`.

### 3.1 Raw factor measurements

All measurements use lifecycle `i`, a lookback of `n` closed 5-minute buckets `b = 1..n` ending at the as-of bucket, `R_i^start` (the TAO reserve at the last block at or before the window start), and `R_i^T` (the TAO reserve at `as_of_block`). Dividing by `R_i^start` makes pools of different size comparable. It is the same reserve-fraction idea the whale detector already uses.

| Factor | Raw value `x_i` | Source columns | NULL when |
| --- | --- | --- | --- |
| Capital flow | `sum_b user_net_tao_rao_{i,b} / R_i^start` | `capital_flows` 5m, `subnet_pool_snapshots` | Any bucket's `user_net_tao_rao` is NULL, or `R_i^start` is NULL or 0 |
| Price momentum | `ln(C_{i,T} / C_{i,T-n})`, equal to the sum of log returns | spot-state 5m candles | Either close is NULL, or any return in the window is NULL (a gap) |
| Whale behavior | `(sum value_tao_rao of large_buy - sum value_tao_rao of large_sell) / R_i^start`, over whale events with this `lifecycle_id` and `event_time` in the window | `whale_events` | Any bucket in the window has an incomplete scan (flow NULL). With a complete scan and no events, the value is an observed 0 |
| Trading volume | `sum_b (user_buy_tao_rao + user_sell_tao_rao) / R_i^start` | `capital_flows` 5m | Same as capital flow |
| Liquidity | `R_i^T` | `subnet_pool_snapshots` | Reserve NULL, or spot stale |
| Subnet fundamentals | Mean `tao_in_emission_rao` over the blocks in the window | `subnet_pool_snapshots` | Any block in the window has a NULL emission. See decision D2 |
| Market regime | Mapping of the lifecycle's regime label at `as_of_block` (section 5) | `market_regimes` | No regime row, or label `uncertain` with reason `insufficient_history` |

Notes:

- `large_transfer` whale events have no lifecycle and are not market activity, so they are not counted.
- Volume uses the user buy and sell definitions in `MARKET_CALCULATIONS.md` (buy `tao_net`, sell `tao_gross`). Transfers, root stake, and the protocol residual are not volume.
- Liquidity currently has no round-trip cost component, because `liquidity_estimates` is empty and the quote size is undecided. See decision D3.

### 3.2 Normalization: cross-sectional mid-rank percentile

For each factor `k` except market regime, rank the raw values across the scoring universe `U` at the same `as_of_block`:

```
f_k(i) = 100 * (rank_k(i) - 1) / (N - 1)
```

- `N = |U|` is the size of the universe.
- `rank_k(i)` is the ascending rank of `x_i`, from 1 to `N`. Higher raw values get higher ranks.
- Tied values share the average of their ranks, the same tie rule as `_ranks` in `app/analytics/correlation.py`.
- Higher is better for every factor, so no factor is inverted.

Why this scale:

- It is bounded to [0, 100] by construction, so no outlier cap is needed. A single extreme value takes rank N and cannot stretch the others.
- It does not depend on scale or units, and it does not assume a distribution. Flow, volume, and whale values are heavy-tailed, and on current data most of them are exactly 0.
- It is deterministic and exactly reproducible in `Decimal`.

Alternatives considered:

- **Clipped z-score**: the result depends on the clip level, and it needs a distribution assumption to map onto 0–100.
- **Min-max scaling**: a single outlier dominates it.
- **Time-series percentile against the lifecycle's own history**: more meaningful for regime change, but it needs weeks of history per lifecycle.

**Scoring universe `U`**: `alpha_amm` lifecycles at `as_of_block` that pass every gate in 3.4 and have all six raw values (3.1) non-NULL. A shared universe means every factor percentile is computed over the same `N`. If `N < min_universe`, every row at that block is excluded with `universe_too_small`.

**Market regime factor**: a fixed mapping, not a percentile.

| Subnet label | `f` |
| --- | ---: |
| bullish | 100 |
| sideways | 50 |
| high_volatility | 25 |
| bearish | 0 |
| uncertain, ambiguous trend (`1 <= abs(t) < 2`) | 0 |
| uncertain, insufficient or stale data | NULL, so the score is excluded |

This follows the existing rule that `uncertain` does not become a positive score. See decision D4.

### 3.3 Missing factors

The existing rule stays: if any factor is NULL, `score` is NULL, `excluded_reason = missing:<factors>`, and the weights are not rescaled. Every component row is still written with its `factor_score` (NULL where missing). The raw value `x_i`, `N`, the rank, and the source primary keys go in `score_components.evidence`.

### 3.4 Eligibility gates

A lifecycle that fails a gate gets an excluded row, not a low score.

| Gate | Rule | Proposed default |
| --- | --- | --- |
| Market kind | `market_kind = alpha_amm` | Fixed |
| Lifecycle age | `as_of_block - first_seen_block >= lookback blocks` | Equals the lookback, 7,200 blocks for 24h |
| History | All `n` buckets in the window are complete | `min_bucket_coverage = 1.0` (strict) |
| Spot freshness | 2.3 | `max_spot_age_blocks = 5` |
| Price activity | Active 5m returns in the window `>= min_active_returns` | 24 of 288 (8%). Proposed, see D5 |
| Reserve | `R_i^T >= min_reserve_tao` | 100 TAO (on current data this excludes 1 of 128). Proposed |
| Data quality | No open or quarantined `data_quality_issues` row whose `object_key` names this lifecycle, or whose block falls in the window and touches its events | On |
| Universe | `N >= min_universe` | 20 |

### 3.5 Ranks

The existing `assign_ranks` is unchanged: highest score is rank 1, ties break by `lifecycle_id`, and excluded rows are unranked.

### 3.6 Cadence

One evaluation per closed hour (12 buckets). Proposed: `btas.scoring.every_buckets = 12`. That is 128 score rows and 896 component rows per hour.

### 3.7 Limitations and risks

- **Relative, not absolute.** Percentiles rank subnets against each other. In a market-wide decline, the least-bad subnet still scores 100. The global regime (section 5) is the context for that and should be shown beside the ranking.
- **Ties at zero compress the middle.** With most whale and flow values at exactly 0, many subnets share one mid-rank. For example, if 100 of 128 share the lowest whale value 0, they all get rank 50.5 and `100 * 49.5 / 127 = 38.98` on that factor.
- **Double counting.** Price momentum (20) and the market regime factor (5) both derive from spot returns, and capital flow (25) and trading volume (15) both derive from the same trade rows. The approved weights were set before this overlap was quantified.
- **Reserve-normalized flow favors small pools.** A modest trade in a small pool is a large fraction. The reserve gate limits the worst cases.
- **Fundamentals are thin.** Emission only reflects the network's emission allocation, not product quality.
- **Not a probability.** The score is a research priority. Weights are untested hypotheses until BTBS runs an out-of-sample test.

## 4. Correlations (proposed version `btas-correlation-v2`)

### 4.1 Input and alignment

- **Basis**: `alpha_tao` only. `alpha_usd` waits for `tao_price_history` rows.
- **Series**: simple returns of spot-state candle closes (2.2). Prices are never correlated, because price levels trend and give spurious correlation.
- **Alignment**: by `bucket_start`. The existing `aligned()` function aligns by block number, which does not fit candle returns. A pair keeps a bucket only when both returns are non-NULL. Missing returns are dropped pairwise and never filled.

### 4.2 Windows

| Window | Return interval | Expected returns `n_exp` | Proposed `min_observations` |
| --- | --- | ---: | ---: |
| 24h | 5m | 288 | 230 |
| 7d | 1h | 168 | 134 |
| 30d | 1h | 720 | 576 |

`min_observations = max(30, ceil(min_coverage * n_exp))`, with proposed `min_coverage = 0.8`. The window-to-interval map is configurable. A 4h interval would need 4h candles, which are not built yet.

Each side of a pair also needs `min_active_returns` active returns inside the aligned sample. Proposed: 20% of `n_exp`, so 58, 34, and 144. Without this rule, two mostly flat series produce a large correlation from a handful of coincident moves.

### 4.3 Coefficients

Both methods are already implemented in `app/analytics/correlation.py`, and their math is unchanged.

```
Pearson:  r = sum (x - x_bar)(y - y_bar) / sqrt( sum (x - x_bar)^2 * sum (y - y_bar)^2 )
Spearman: Pearson applied to average ranks of x and y
```

The result is NULL when the pair count is below `min_observations`, either side is below `min_active_returns`, or either side has zero variance.

The stored `observations` is the aligned pair count. The schema has no evidence column, so the active counts are not stored, and the gate that used them is not visible in the row. See D6.

**Spearman is the primary display**, because it is robust to the single-bucket spikes these series contain. Pearson is stored beside it, and a large gap between the two is itself a sign of an outlier-driven relationship.

### 4.4 Universe and volume

128 lifecycles give 8,128 pairs. With 3 windows and 2 methods that is 48,768 rows per run.

Proposed:

- Restrict the universe to the top `correlation_universe = 50` `alpha_amm` lifecycles by TAO reserve at `as_of_block`. That gives 1,225 pairs, or 7,350 rows per run.
- Run every 12 buckets (hourly) for 24h, and daily for 7d and 30d.

See D7.

### 4.5 Interpretation aid (documentation only)

Under no correlation, the sampling standard error of `r` is about `1/sqrt(n)`. With 230 observations, `abs(r) < 0.13` is indistinguishable from noise at roughly 2 standard errors. With 1,225 pairs, about 5% of them, around 60 pairs, will exceed that level by chance alone. The dashboard should state this beside the table and must not present a single coefficient as a finding.

### 4.6 Limitations and risks

- Stale prices (zero returns) bias the magnitude toward 0 and make timing artificial: two pools that both trade during busy hours look correlated.
- A common factor dominates. All alpha prices are quoted in TAO, so a TAO-wide move shows up as correlation between every pair. A residual correlation against a market index is not proposed here.
- Correlation is unstable over short windows and is not a hedge ratio. BTSS `relative_value` imports `pearson`, and its signature stays unchanged.

## 5. Market regimes (proposed version `btas-regime-v2`)

The label set is fixed in `DATA_CONTRACTS.md`: `bullish`, `bearish`, `sideways`, `high_volatility`, `uncertain`. `volatility_label` is a separate column. These rules are deterministic, and the same inputs give the same label.

### 5.1 Subnet regime

Inputs are the `n` log returns `g_1..g_n` of spot-state 5m closes in the window ending at the as-of bucket. Proposed `L = 24h`, so `n = 288`.

```
G     = sum g_t = ln(C_T / C_0)                 cumulative log return
mu    = G / n
sigma = sqrt( sum (g_t - mu)^2 / n )            population std, per 5m, not annualized
t     = G / (sigma * sqrt(n)) = sqrt(n) * mu / sigma    trend strength
```

`t` is the drift measured in units of its own noise. It needs no annualization and does not depend on the price level.

**Volatility label** (needs a baseline):

```
sigma_base = median of sigma over the previous D non-overlapping 24h windows of the same lifecycle
v          = sigma / sigma_base
volatility_label = "high" if v >= v_high, "normal" otherwise, NULL if sigma_base is unavailable
```

Proposed `D = 7` and `v_high = 2.0`. The baseline uses only windows that ended before the current one starts, so there is no look-ahead.

**Label decision**, first match wins:

| # | Condition | Label | Reason in `evidence` |
| --- | --- | --- | --- |
| 1 | Fewer than `min_coverage * n` non-NULL returns, spot stale, or window before `first_seen_block` | uncertain | `insufficient_history` / `stale_spot` |
| 2 | Active returns `< min_active_returns`, or `sigma = 0` | uncertain | `inactive_price` |
| 3 | `t >= t_trend` | bullish | `trend` |
| 4 | `t <= -t_trend` | bearish | `trend` |
| 5 | `volatility_label = high` | high_volatility | `volatility` |
| 6 | `abs(t) < t_flat` | sideways | `flat` |
| 7 | otherwise (`t_flat <= abs(t) < t_trend`) | uncertain | `ambiguous_trend` |

Proposed: `t_trend = 2.0`, `t_flat = 1.0`, `min_coverage = 0.9`, `min_active_returns = 24` (8% of 288).

A strong trend outranks high volatility. In that case the row is `bullish` or `bearish` with `volatility_label = high`. When the volatility baseline is not yet available (under 8 days of history), rule 5 cannot fire. The row is then labeled by rules 3, 4, 6, and 7 with `volatility_label` NULL, and the evidence says so.

`confidence` stays NULL. It is not a probability, and no calibrated confidence method exists. `evidence` stores `n`, active count, `G`, `sigma`, `t`, `sigma_base`, `v`, the rule number, and the parameter set.

### 5.2 Global regime

The global row (`lifecycle_id` NULL) applies the same rules to a reserve-weighted index of subnet log returns:

```
w_i = R_i^start / sum_j R_j^start        over alpha_amm lifecycles in U_g
m_t = sum_i w_i * g_{i,t}
```

`U_g` contains the lifecycles with every return in the window observed and a non-NULL `R^start`. The weights are fixed at the window start, so later reserve changes do not leak backward. If `U_g` covers less than `global_min_reserve_share = 0.9` of the total `alpha_amm` TAO reserve, the row is `uncertain` with reason `insufficient_coverage`.

Breadth is recorded in the evidence only: the counts of subnet labels at the same block.

A global label means alpha against TAO, not USD.

### 5.3 Cadence

Every 12 buckets (hourly), for all `alpha_amm` lifecycles plus one global row.

### 5.4 Limitations and risks

- The thresholds (`t = 2`, `t = 1`, `v = 2`) are conventional starting points, not fitted values. Labels are sensitive to them near the boundaries.
- Five-minute log returns of stale series overstate `t`. One move after a long flat period gives a small `sigma`. The active-return gate limits this but does not remove it.
- A 24-hour window lags turning points by design.
- Labels describe the past window and do not predict the next one.

## 6. Parameters (proposed YAML)

All of these would be new keys under `btas:` in `config/base.yaml`. Until they are approved and set, the current `method_not_configured` state stays.

```yaml
btas:
  scoring:
    lookback: 24h
    every_buckets: 12
    min_universe: 20
    min_bucket_coverage: "1.0"
    max_spot_age_blocks: 5
    min_active_returns: 24
    min_reserve_tao: "100"
    quality_gate: true
    regime_factor: {bullish: 100, sideways: 50, high_volatility: 25, bearish: 0, ambiguous: 0}
  correlation:
    windows: {24h: 5m, 7d: 1h, 30d: 1h}
    methods: [pearson, spearman]
    min_coverage: "0.8"
    min_observations_floor: 30
    min_active_fraction: "0.2"
    universe_top_by_reserve: 50
  regime:
    lookback: 24h
    every_buckets: 12
    min_coverage: "0.9"
    min_active_returns: 24
    t_trend: "2.0"
    t_flat: "1.0"
    vol_baseline_windows: 7
    vol_high_ratio: "2.0"
    global_min_reserve_share: "0.9"
```

`btas.correlation_min_observations` (currently `null`) would be replaced by `btas.correlation.min_coverage` and `min_observations_floor`.

## 7. Verified defect in the anomaly z-score (for a separate decision)

`app/processing/anomalies.py::zscore` computes `(x - mean) / std` over a window of `min_points = 30` returns that **includes the current return `x`**, with the population standard deviation. For any such window, `abs(z) <= (n - 1) / sqrt(n)` with sample std, and `abs(z) <= sqrt(n - 1)` with population std (Shiffler, 1988). For `n = 30` that ceiling is `sqrt(29) = 5.3852`.

Evidence:

- The 12 open anomalies have observed values up to `abs(z) = 5.38512`, right at the ceiling.
- `z_critical = 6` can never be reached, so the `critical` severity is unreachable.
- In 9 of the 12 windows, between 12 and 23 of the 30 returns are exactly zero, so the flagged moves are mostly the first move after a flat period.

Options:

- **A.** Score `x` against the previous `min_points` returns, excluding `x` from the mean and std. This is the usual out-of-sample z-score. It removes the ceiling and is the more defensible test.
- **B.** Keep the formula and lower `z_critical` below 5.385.
- **C.** Add an active-return minimum to the anomaly window, in addition to A or B.

Approved: A plus C. `prior_zscore` in `app/processing/anomalies.py` scores `x` against the previous 30 returns and returns NULL when fewer than `min_active_returns` of them are non-zero. `zscore` is unchanged for other callers. Existing rows keep their parameter set.

## 8. Tests and acceptance criteria

All unit tests use hand-computed values with `Decimal` and exact or 1e-10 tolerances. Database tests run inside a rolled-back transaction on a database whose name ends in `_test`. No test opens a chain socket.

### 8.1 Known numerical examples

**Percentile with ties.** Raw `[10, 20, 20, 40]`, `N = 4`. Ranks `[1, 2.5, 2.5, 4]`. `f = [0, 50, 50, 100]`.

**Weighted score.** `f = {capital_flow 80, price_momentum 60, whale_behavior 50, trading_volume 40, liquidity 70, subnet_fundamentals 30, market_regime 100}`:
`(25*80 + 20*60 + 15*50 + 15*40 + 10*70 + 10*30 + 5*100) / 100 = 6050 / 100 = 60.5`.

**Exclusion.** The same input with `whale_behavior = NULL` gives `score = NULL`, `excluded_reason = missing:whale_behavior`, and 7 component rows, one of them NULL.

**Capital flow raw.** Flows `[+5, -2, 0]` TAO with `R^start = 1000` TAO give `x = 3 / 1000 = 0.003`. If one bucket is NULL, then `x` is NULL.

**Pearson.** `x = [1, 2, 3, 4, 5]`, `y = [2, 4, 5, 4, 5]`. `Sxy = 6`, `Sxx = 10`, `Syy = 6`. `r = 6 / sqrt(60) = 0.7745966692`.

**Spearman, same data.** Ranks of y are `[1, 2.5, 4.5, 2.5, 4.5]`. `Sxy = 7`, `Syy = 9`. `rho = 7 / sqrt(90) = 0.7378647874`.

**Correlation gates.** 229 aligned pairs at 24h gives NULL. 230 pairs with one side having 57 active returns gives NULL. A constant series gives NULL.

**Regime, bullish** (test parameters `n = 4`, minimum gates set to 1). `g = [0.02, 0.01, 0.03, 0.02]`: `G = 0.08`, `mu = 0.02`, `sigma = sqrt(0.0002 / 4) = 0.0070710678`, `t = 0.08 / (0.0070710678 * 2) = 5.6568542`. Label `bullish`.

**Regime, sideways.** `g = [0.01, -0.01, 0.01, -0.01]`: `G = 0`, `sigma = 0.01`, `t = 0`. Label `sideways`.

**Regime, ambiguous.** `g = [0.03, 0.01, 0.00, -0.01]`: `G = 0.03`, `mu = 0.0075`, `sigma = sqrt(0.000875 / 4) = 0.0147902651`, `t = 0.03 / 0.0295805302 = 1.0141851`. Label `uncertain`, reason `ambiguous_trend`, regime factor 0.

**Regime, high volatility.** `t = 0.5`, `sigma = 0.02`, `sigma_base = 0.008`, `v = 2.5`. Label `high_volatility`. The same row with `t = 2.5` gives `bullish` with `volatility_label = high`.

**Regime, insufficient history.** 250 of 288 returns observed (below 0.9 * 288 = 259.2). Label `uncertain`, reason `insufficient_history`, regime factor NULL.

### 8.2 Property and boundary tests

- Every factor score is in `[0, 100]`, the minimum raw value maps to 0, the maximum to 100, and `N = min_universe - 1` excludes every row.
- Adding a row with a later `block_number` does not change any score, correlation, or regime at an earlier `as_of_block` (look-ahead test).
- A NULL bucket never becomes 0 in a raw factor.
- A netuid re-registered as a new lifecycle starts with `insufficient_history`.
- A lifecycle with `ended_block <= as_of_block` gets no row.
- Root gets no score or subnet regime.
- Pair order is canonical (`lifecycle_a < lifecycle_b`), and swapping inputs gives the same row.
- The pipeline is idempotent: running a pass twice at the same `as_of_block` leaves the same rows.

### 8.3 Acceptance

1. All unit and property tests pass, and the safe suite stays green.
2. On `btis_test` with the current 3 hours of data, every module reports `insufficient_history` with the observed counts. Nothing is published, and nothing is filled in.
3. After a continuous collect of at least 24 hours: scores and 24h correlations publish, each excluded row names its gate, and a hand recomputation of 3 randomly chosen score rows and 3 correlation rows from SQL matches to 1e-10.
4. The dashboard shows score, rank, components, and exclusion reasons; Spearman first, with the noise band from 4.5; and regime label, `t`, `sigma`, and the volatility label. The 409 `method_not_configured` notices go away only for streams whose pass has run.
5. `execution_enabled` stays false everywhere. No row claims a probability.

## 9. Affected source files (on approval)

| File | Change |
| --- | --- |
| `app/analytics/scoring.py` | Raw factor functions, percentile normalization, gates, regime mapping, new `SCORE_VERSION`. `score_rows` and `assign_ranks` keep their contract |
| `app/analytics/correlation.py` | Bucket-aligned returns, active-return gate, window map, regime rules (5.1, 5.2), new version strings. `pearson` and `spearman` signatures unchanged for BTSS |
| `app/analytics/pipeline.py` | Three passes (`analytics_scores`, `analytics_correlations`, `analytics_regimes`) with checkpoints and `insufficient_history` outcomes. Regimes run before scores |
| `app/config/settings.py` | `ScoringSettings`, `CorrelationSettings`, `RegimeSettings` under `BtasSettings`, with validation |
| `config/base.yaml` | The keys in section 6 |
| `app/api/dashboard.py` | Pending notices per stream, Spearman-first correlation table with noise note, regime evidence, score components |
| `app/processing/anomalies.py` | Only if an option in section 7 is approved |
| `tests/test_btas_scoring.py`, `tests/test_btas_correlation.py` | Extended with section 8 cases |
| `tests/test_btas_regime.py` | New |
| `tests/test_btas_pipeline.py`, `tests/test_btas_dashboard.py` | New pass outcomes and display |
| `docs/btas/SCORING_MODEL.md`, `docs/btas/ANALYTICAL_METHODS.md`, `docs/MARKET_CALCULATIONS.md` | Approved formulas and versions, including the log return |
| `docs/btas/KNOWN_LIMITATIONS.md`, `docs/PROGRESS.md` | Status |

With D6 approved, migration `0007_correlation_evidence` adds `subnet_correlations.evidence` (JSONB). The other tables already had the columns. `app/analytics/derived.py`, `migrations/versions/0007_correlation_evidence.py`, and `tests/test_btas_methods_pipeline.py` were added in the implementation.

## 10. Decisions needed

| # | Decision | Proposed |
| --- | --- | --- |
| D1 | Normalization | Cross-sectional mid-rank percentile (3.2) |
| D2 | Subnet fundamentals source | Chain emission `tao_in_emission_rao` only, recorded with source `chain:subnet_pool_snapshots`. The alternative keeps the factor NULL, which excludes every score until a vendor is approved |
| D3 | Liquidity factor without quotes | TAO reserve only, version-tagged. Adding round-trip cost later needs the quote-size conflict resolved, and it would be a new version |
| D4 | Regime factor mapping | Table in 3.2 |
| D5 | Activity gates | 8% active 5m returns for scores and regimes, 20% for correlation pairs |
| D6 | Correlation evidence | Accept that active counts are not stored, or add an `evidence` column (migration 0007) |
| D7 | Correlation universe | Top 50 by TAO reserve. Hourly for 24h, daily for 7d and 30d |
| D8 | Lookbacks and thresholds | Section 6 values |
| D9 | Anomaly z-score defect | Option A plus C (section 7) |
