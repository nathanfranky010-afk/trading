# Scoring model

The mission fixes the research-priority identity and the initial weights. It does not yet fix how a raw measurement becomes a 0–100 factor score. `btas-score-identity-v1` scores factor scores that are already on that scale. It does not turn a raw measurement into a factor score.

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

These directions are the mission’s intent and still need a numeric definition:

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

No `score_version` string is assigned in Phase 01, because the normalization method is part of the version. The first implementation phase for scoring picks the method, records it here, and then uses that version on every row.

## Unresolved

- The robust scale: rank, percentile, or a clipped z-score, and the sample that estimates it
- Outlier caps
- Minimum number of closed buckets per factor
- Whether whale and fundamental factors may be optional exclusions while the other five still publish, which would contradict the “do not renormalize” rule if their weights remain in the denominator. Phase 01 keeps them required. Changing that is an approval
