# Scoring model

The mission fixes the research-priority identity and the initial weights. `btas-score-identity-v1` combines factor scores that are already on the 0–100 scale. `btas-score-pctrank-v1` (see Version) turns raw measurements into those factor scores.

## Identity

Weights are percentages and sum to 100:

| Factor | Weight |
| --- | ---: |
| Capital flow | 25 |
| Price momentum | 20 |
| Whale behavior | 15 |
| Trading volume | 15 |
| Liquidity | 10 |
| Subnet fundamentals | 10 |
| Market regime | 5 |

For a lifecycle at one as-of block:

`score = sum(weight_pct × factor_score) / 100`

Each `factor_score` is on a 0–100 scale. The result is on a 0–100 scale. This is a research priority. It is not a probability of profit and not a trading instruction.

If any factor in the configured set is NULL, `score` is NULL and `excluded_reason` says which factor is missing. The remaining weights are not scaled up to replace it. Coverage is reported beside the exclusion.

The initial weights are hypotheses. Later BTBS work is where they get an out-of-sample test. BTAS does not claim that test.

## Direction

These directions are the mission’s intent. The numeric definitions are under Version:

| Factor | Higher score means |
| --- | --- |
| Capital flow | Stronger net user inflow relative to the approved baseline |
| Price momentum | Stronger approved momentum in TAO, with USD only when TAO/USD exists |
| Whale behavior | Larger observed accumulation by the configured whale rule. Intent is not a factor |
| Trading volume | Higher executed volume. Reserve changes that are not trades do not count |
| Liquidity | Deeper approved liquidity and a lower estimated round-trip cost |
| Subnet fundamentals | Only sourced fundamentals. Missing fundamentals exclude the factor rather than scoring as zero |
| Market regime | Agreement with the configured regime rule. `uncertain` does not become a positive score |

## Gates

Configurable, defaulting to exclusion rather than a low score:

- Stale inputs relative to the ingestion checkpoint
- History shorter than the factor’s warm-up
- Liquidity below a configured TAO reserve
- Estimated round-trip cost above a configured bound
- Root, or any lifecycle that is not `alpha_amm`
- A data-quality issue on a block the factor uses

Eligibility gates are recorded on the score row. They are separate from a low factor score.

## Version

Rows from the pass carry `score_version = btas-score-pctrank-v1`, approved 2026-11-20. The full definition, examples, and gates are in `METHODS_PROPOSAL.md` section 3. Parameters are under `btas.scoring` in `config/base.yaml`.

Over the 24h lookback, with `R` the TAO reserve at the last block before the window:

| Factor | Raw value |
| --- | --- |
| Capital flow | Sum of `user_net_tao_rao` over the window, divided by `R`. Any NULL bucket makes it NULL |
| Price momentum | `ln(C_T / C_0)` of the spot closes |
| Whale behavior | Whale buy value minus whale sell value, each trade counted once, divided by `R` |
| Trading volume | Sum of user buy and sell TAO, divided by `R` |
| Liquidity | TAO reserve at the as-of block |
| Subnet fundamentals | Mean `tao_in_emission_rao` per block, source `chain:subnet_pool_snapshots` |
| Market regime | bullish 100, sideways 50, high_volatility 25, bearish 0, uncertain with `ambiguous_trend` 0, any other uncertain NULL |

The first six are turned into factor scores by cross-sectional mid-rank percentile across the eligible universe at the same as-of block: `100 * (rank - 1) / (N - 1)`, with tied values sharing the average rank. The size of an outlier does not change any other row's factor score.

Gates are applied before missing factors, in this order: `insufficient_history`, `stale_spot`, `inactive_price`, `below_min_reserve`, `quality_issue`, `universe_too_small`. All seven factors stay required. A missing factor makes the score NULL, and the weights are not renormalized.
