# BTIS quantitative analytics v1

This is an opt-in research study, not a replacement for published BTAS scores or an input to the paper worker. It compares three regime models and two signal models at identical historical decisions. All outputs are observations, forecasts, candidates, or abstentions; none are orders.

## Run it

From the repository root, using the installed project environment:

```sh
python tests/fixtures/market/quant_archive.py > /tmp/btis-synthetic-archive.json
python -m app.workers.analytics --quant-study /tmp/btis-synthetic-archive.json > /tmp/btis-study.json
python -c 'import json; print(json.load(open("/tmp/btis-study.json"))["holdout"])'
```

Replay reads the file, not configuration, RPC, wallet state, or a database. The report records the normalized input SHA-256, dataset revision, spec, and versions of the factors, models, migration method, and quote model. Keep the archive with the report to reproduce a comparison.

To collect a **new** observational frame from a running research warehouse, the existing analytics CLI also accepts:

```sh
python -m app.workers.analytics --quant-capture 10 > /tmp/btis-frame.json
```

This reads the configured research/test PostgreSQL database in read-only repeatable-read transactions. Both the requested and connected database must have a name ending in `_test`. It does not start a collector, request runtime quotes, write a table, or apply a migration. A warehouse replayed from an old checkpoint generally **cannot** provide contemporaneous observations. The command refuses such a head rather than relabeling a backfill. One frame isn't a study; collect frames at heights on the same stride, leaving unavailable slots absent.

New captures also carry the header's runtime spec when known, for the independent [adaptive portfolio study](./adaptive-portfolio-v1.md). This field is optional for v1 analytics replay; legacy archives retain their original normalized checksum.

## Input and output contracts

The executable [archive contract](../../app/analytics/quant_archive.py) embeds the existing [market, quote, and feature contracts](../../app/strategy/contracts.py) and [classified stake events](../../app/analytics/capital_flows/compute.py). The [runnable fixture](../../tests/fixtures/market/quant_archive.py) is a complete example. The outer JSON is:

```json
{
  "schema_version": "btis-quant-capture-v1",
  "network": "finney",
  "dataset_revision": "my-sealed-research-series-1",
  "data_kind": "archived_observations",
  "spec": {
    "stride_blocks": 10, "window": 4, "reference_rao": 1000000000,
    "whale_min_rao": 1000000000, "extra_cost_per_leg_rao": 0,
    "calibration_from": 1400, "test_from": 1620
  },
  "frames": [],
  "links": []
}
```

The numbers above illustrate the format, not recommended policy. Choose actual split heights, costs and factors **before** inspecting holdout outcomes. Put each parsed capture JSON object into `frames` in chronological order. For a custom predictor set, `spec.factors` is an ordered array of distinct dimensionless names from [the factor catalogue](../../app/analytics/quant_features.py); raw rao is not a valid predictor. The network label refers to the warehouse's configured chain, not independently verified genesis identity.

| Record | Required meaning |
| --- | --- |
| Frame | One network, stride, block height/hash and timezone-aware decision time. For observational data, the next header must name this hash as parent and have a strictly later chain time. No successor prices, features or events are used. |
| Market capture | An open alpha lifecycle, its netuid, source ID, market hash/height, event time, observed time, available time/block, quality, and integer spot/reserves when known. Eligible observations satisfy `source block = available block = B` and `event ≤ observed ≤ available ≤ decision`. Latest eligible revision wins; conflicting simultaneous revisions are rejected. Past coverage never follows a recycled netuid. |
| Trade scan | The closed interval `(B − stride, B]`. A known empty array means observed zero; null means unknown. The exporter checks linked headers, raw event counts, the classifier height **and hash**, classification coverage and lifecycle tenure. Rotation also needs a sealed list of covered lifecycle IDs (`trade_universe`); partial coverage is not a full-market observation. On-chain block/event identity deduplicates detector repeats. |
| Quote | An existing runtime-model observation at the same lifecycle and height, exact direction and integer input size; quote time must lie between the header time and the capture's availability. The exporter excludes stale quotes. Missing output or fee, conflicting receipts, wrong sizes and legacy models are not interpolated. Withheld or missing impact never qualifies an entry. |
| Optional evidence | TAO emission is taken from the pinned pool. A normalized incentive scalar and dated social calls may be supplied in a sealed capture. Each call carries a post ID, public handle, direction, past hit/resolution counts, history cutoff and availability height/time. Entity evidence separately supplies a public wallet, pseudonymous candidate, basis, strength, immutable source and both availability clocks. The exporter leaves unobserved enrichment absent. |
| Feature/report | Each holdout feature has a source, lifecycle (decision key), block, observed/available times, version, parameters, quality, missing reason and input references. `sources` resolves capture references; `peer_universes` resolves shared cross-sectional provenance once per pin. Decisions contain no later outcomes. `outcomes` and `switch_outcomes` are separate; null is unscorable, not a zero return. `holdout` gives the comparable sample counts and number of empty-market frames. |

A warehouse capture timestamps the snapshot **after** reading all its sources, then checks only the next header in a fresh transaction. It must show the snapshot was already available before the next block. Missing proof within 30 seconds, stale heads and a parent mismatch cannot produce a verified frame. External archives still depend on truthful receipt times, complete scans, correct labeling, and the integrity of the archive producer; a hash detects later changes, not false original observations.

## Methods and units

- **Factors.** Momentum is simple return over one slot and over `window` contiguous slots. Relative strength ranks the latter among comparable lifecycles visible at that pin; tied ranks are averaged and at least two peers are required. Reported inputs distinguish this from a full-market rank. Buy flow is net TAO in; sell flow is gross TAO out. Flow acceleration is the change in net flow divided by the opening TAO reserve. Whale flow uses the configured gross trade threshold. Depth is the observed TAO reserve; order-to-depth and the runtime entry's TAO slippage/input are size-specific. A missing bar breaks a window. Missing liquidity or an invalid divisor produces null.
- **Volatility and fundamentals.** Adjacent positive closes produce log returns. Realized volatility is their unannualized population standard deviation; downside volatility is the square root of the mean squared negative part, including zero for positive returns. TAO emission uses relative change, incentive uses a difference. Social sentiment averages the latest qualifying call per normalized, non-excluded source, signed and weighted by its prior hit rate. The existing source minimum is 20 resolved calls and 55% hits, strictly prior to the decision block. No qualified source is missing evidence, not neutral sentiment.
- **Regimes.** The rolling baseline forecasts the next log return with the window mean. It reports its sign, trend/range from the existing trend statistic (trending at |t| ≥ 2, range at |t| ≤ 1), volatility relative to the preceding nonoverlapping window (high ≥ 2×, low ≤ ½×), and contraction when the TAO reserve falls. K-means estimates three clusters and their empirical transitions. A three-state diagonal-Gaussian HMM fits return, realized volatility and reserve change using training-only scaling, separate contiguous lifecycle sequences, 20 EM iterations, unit transition pseudocounts and a 0.01 standardized variance floor. At decision time only forward filtering is used; gaps reset the prior. State indices are ordered by fitted return, not universal market labels. Compare all three forecasts by mean squared next-log-return error on the same observed rows. For the distinction between filtering and training-time smoothing, see [Rabiner's HMM tutorial](https://web.ece.ucsb.edu/Faculty/Rabiner/ece259/Reprints/tutorial%20on%20hmm%20and%20applications.pdf).
- **Fusion and abstention.** Training-only standardized factors feed two arms: a signed weighted sum with weight proportional to `1 / (1 + sum of absolute off-diagonal correlations)`, and ridge regression of next-slot net return (penalty 0.1). Constant features have zero weight. Each emits additive contributions; ridge also reports its intercept. Fit each score's sigmoid on a **separate** calibration period; require at least eight samples, two positives and two nonpositives, and nonconstant scores. Holdout Brier scores are compared with the frozen training prevalence on common observations. A candidate requires a positive ridge net-return estimate, calibrated probability ≥ 0.55 and a usable exact entry. Otherwise report `ABSTAIN` and why. See the [scikit-learn calibration guide](https://scikit-learn.org/stable/modules/calibration.html) for the disjoint-fit rationale. The implementation uses the project's existing NumPy dependency.
- **Costs and units.** Let `Q` be gross TAO subunits sent to the entry quote, `A` its alpha subunit output, `T` the TAO subunit output from selling exactly `A` next slot, and `c` an additional fixed TAO cost per leg. Committed cash is `Q+c`; net result is `T−Q−2c`; the regression target divides that result by committed cash. Runtime fees and size-dependent slippage/impact are already reflected in the outputs; do not subtract them twice. Buy swap fees are in TAO subunits, sell swap fees in alpha subunits. All quantities, cash differences, costs and sums use integers; ratios/statistics use Decimal, and model fitting/scoring uses dimensionless floating-point values. Zero extra cost is an explicit scenario, not a claim that transaction or latency costs are zero.
- **Capital rotation and whales.** Within a complete window, match each public wallet's sells FIFO to its later buys, in block/event order. Same-lifecycle rebuys consume proceeds too. Persistence requires sells and buys in at least two distinct slots each, and positive matched flow after reverse flow. Each edge retains evidence and which wallets met the whale threshold on both legs. Compare two arms starting with identical source alpha: hold, or quote its full sale and a destination purchase funded by the proceeds after both extra costs. At the next slot compare both full liquidations net of their terminal cost. There is no substitution of spot marks for exits. Accumulation/distribution is net classified whale flow; FIFO is possible funding, not proof. Signed attestations, public labels and shared funding are separately attributed, uncalibrated link strengths. Timing alone does not link wallets, competing hypotheses are retained, and balances are not merged by inferred identity.

Price/turnover observations from a later slot are used for **labels only**. Training labels must end strictly before the calibration boundary, and calibration labels strictly before the holdout boundary. All lifecycles share the block boundaries. The unsupervised regime fits stop before calibration; subsequent state filtering updates posteriors, not parameters. Inadequate samples yield no fitted model or no calibrated probability.

## Reproducible fixture check — not market evidence

The generator uses seed 391, two artificial lifecycles, 84 pins from block 1000 at stride 10, and invented integer quote receipts. It is not a Bittensor pricing simulator. There are 70 complete training examples, 42 calibration examples, and 44 holdout decisions at 22 pins. Both comparison sets have 42 realized outcomes. There are 32 abstentions; 11 of 12 candidates have a realized outcome. The final pin has no next-slot label.

| Held-out metric (lower is better) | Baseline | Alternative | Alternative |
| --- | ---: | ---: | ---: |
| Next log-return MSE | Rolling 0.000252960 | K-means 0.000149846 | HMM 0.000134320 |
| Net-positive Brier score | Training prevalence 0.236395 | Correlation-weighted 0.213746 | Ridge 0.140320 |

These numbers test implementation and chronology. They do **not** establish market profitability or model superiority. Opportunities can overlap, outcomes on two subnets are not independent, exact quotes select a nonrandom subset, and this is one held-out interval, not a portfolio backtest. Real deployment of the study needs genuinely contemporaneous archives with both directions at the actual funded sizes. The current standard quote grid may provide few or no complete labels. Never fill those gaps by hindsight, a nearest-size quote or a current market price.
