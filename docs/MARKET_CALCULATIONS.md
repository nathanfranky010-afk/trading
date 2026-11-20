# Market calculations

Every stored figure names its unit and its formula version. `stake-event-spec491-v1` and `pool-spec491-v1` are the versions this phase fixes. Later specs get a new version after their own golden fixtures pass. Spec 492 passed in `tests/test_chain_parse_492.py`, so its stake rows use `stake-event-spec492-v1` and its flows use `capital-flow-spec492-v1`. The fields and the fee identity are the same as spec 491.

Chain base unit: 1 TAO = 1e9 rao, from SDK `RAO_PER_TAO`. Alpha amounts use the same 1e9 base unit per token. The spot integer `price_rao` is rao of TAO per 1 alpha (1e9 alpha-rao).

## Price kinds

| Kind | Definition | Authority |
| --- | --- | --- |
| Spot Alpha/TAO | Runtime `SwapRuntimeApi.current_alpha_price` | Integer `price_rao` |
| Root reference | Mechanism 0 returns 1 TAO per TAO | Verified `price_rao = 1000000000` for netuid 0 |
| Reserve ratio | `SubnetTAO / SubnetAlphaIn` in rao | Reconciliation only |
| Weighted spot | `(w_base / w_quote) * (TAO reserve / alpha reserve)` | Reconciliation only. Official formula in the staking-pools documentation and `balancer.rs` |
| Moving price | `SubnetMovingPrice` I96F32 bits / 2^32 | Chain EMA, not spot |
| Gamma price | `SubnetGammaPrice` bits / 2^64 | Chain fixed-point near spot, not spot. Scale follows the SDK's `{bits}` decoding for U64F64 |
| Executed price | Gross input of the paid-in asset divided by gross output | From stake events |
| Executable price | Quote runtime result for a configured size | `sim_swap_*` |
| Alpha/USD | Spot TAO price times CoinGecko TAO/USD | As-of join, both provenance fields required |

Authoritative spot for netuid 1 at block 9,541,273 is `5,941,902` rao per alpha (`0.005941902` TAO per alpha).

Reserve ratio at the same block: `21925621381626 / 3690000159218249 = 0.005941902557` TAO per alpha.

Quote weight bits `499999994422994217 / 1e18 = 0.4999999944229942`. The published balancer stores quote weight and sets base weight to one minus quote weight. With weights this close to one half, the weighted price and the reserve ratio agree at the `price_rao` precision. BTIS still stores the runtime price. A quality check computes the weighted price from raw bits and opens an issue when it differs from `price_rao` by more than 1 rao after rounding. That check is a detector, not a second official price.

Moving price at the same observation: `25311106 / 2^32 = 0.005893201102`. Gamma bits `108763626747922982 / 2^64 = 0.005896088020`. Both are stored as bits. Neither replaces spot.

## Root

`SubnetMechanism(0) = 0` and `SubnetMechanism(1) = 1`. The swap pallet's `current_price` returns 1 for any mechanism other than 1. Root staking does not move an AMM: the staking documentation states a 1:1 conversion, no swap fee, and no price impact. Root rows use `market_kind=root`. They are excluded from Alpha rankings, Alpha candles, and trade volume.

## Swap fee

Published rule: fee = amount × `FeeRate` / 65535, taken from the input side before the swap. Default cited by the docs is 33, about 0.05%. Live `FeeRate` for netuid 1 is 33.

`quote_stake` of 1 TAO on netuid 1 reported a fee of `0.000503547` TAO, equal to `1e9 * 33 / 65535` rao. The quote is a runtime simulation of that rule.

## StakeAdded (spec 491)

Runtime deposit order:

`StakeAdded(coldkey, hotkey, tao_staked, amount_paid_out, netuid, fee_paid)`

| Field | Position | Meaning |
| --- | --- | --- |
| coldkey | 0 | Signer coldkey |
| hotkey | 1 | Destination hotkey |
| tao_staked | 2 | TAO field, rao |
| amount_paid_out | 3 | Alpha credited, rao |
| netuid | 4 | |
| fee_paid | 5 | Fee rao |

Live check, one event in the sample window: `fee_paid = (tao_staked * 33) // 65535` holds exactly (`2008953 = (3989600000 * 33) // 65535`). The TAO field is the gross input the fee was charged on. Derived values:

- `tao_gross_rao = tao_staked`
- `tao_net_rao = tao_staked - fee_paid`
- `alpha_gross_rao = amount_paid_out`
- `fee_asset = TAO`

`alpha_buy` is this event on an `alpha_amm` lifecycle. On root it is `root_stake_add` and the fee fields stay raw. Executed TAO-per-alpha for a buy is `tao_net_rao / alpha_gross_rao` when alpha output is non-zero, stored as a `NUMERIC` ratio plus the two integers.

## StakeRemoved (spec 491)

Primary unstake deposit:

`StakeRemoved(coldkey, hotkey, amount_paid_out, amount_paid_in, netuid, fee_paid)`

The debug format labels `amount_paid_out` as tao and `amount_paid_in` as alpha. A second deposit site, used when stake moves between keys, emits `StakeRemoved` with an explicit `0` fee and a TAO-equivalent amount. Those rows are `stake_transfer` when a matching transfer event exists in the same extrinsic, not `alpha_sell`. Phase 08's fixture must include one such extrinsic before the classifier is enabled. Until that fixture exists, a `StakeRemoved` whose fee is 0 and whose extrinsic also contains `StakeTransferred`, `StakeMoved`, `StakeSwapped`, or `StakeAndHotkeyTransferred` is typed `stake_transfer`.

For fee-bearing removals on `alpha_amm`:

Live check on the captured event: with `alpha_gross_rao = 1214498135 + 611865`, `611865 = (alpha_gross_rao * 33) // 65535`. The alpha field is the post-fee quantity that entered the swap. Derived values:

- `alpha_gross_rao = alpha_field + fee_paid`
- `alpha_net_rao = alpha_field`
- `tao_gross_rao = tao_field` (TAO paid out to the user)
- `fee_asset = ALPHA`

`alpha_sell` uses this mapping. Executed TAO-per-alpha is `tao_gross_rao / alpha_gross_rao`.

The fee identity is integer division, `fee_paid = (gross_input_rao * fee_rate) // 65535`. A future event that fails that equality is quarantined and the raw event remains. The division truncates, so a floating ratio comparison is not the check.

## What is not a trade

| Observation | Classification |
| --- | --- |
| `Balances.Transfer` | Wallet TAO movement. Fields `from`, `to`, `amount` rao |
| `StakeAndHotkeyTransferred` | Stake ownership move. Runtime comment: TAO-equivalent amount. Same-subnet sample had equal origin and destination netuid. Not buy or sell volume |
| `TransactionFeePaid` | Network fee on the extrinsic. Can be zero |
| Reserve change with no stake event | `protocol_residual` |
| `tao_in_emission`, `alpha_in_emission`, `alpha_out_emission` | Emissions, including protocol liquidity injection |
| Dynamic `emission` field | Ignored. Hardcoded 0 in the runtime function that matches the live struct |
| `SubnetVolume` delta | Chain counter. See below |

A same-subnet `move_stake` does not swap, per the staking documentation. A cross-subnet move is documented as two swaps and may emit stake events plus `StakeSwapped`. Those inner `StakeAdded` / `StakeRemoved` rows count as the swaps. The summary event does not add a second volume.

## Volume counter

`SubnetVolume` is a `u128` incremented in `stake_utils.rs` by `tao.to_u64() as u128` on the way in and by `amount_paid_out.to_u64() as u128` on the way out. A metagraph comment calls it "volume of the subnet in TAO." The stored integer for netuid 1, `858180347280373`, is 858,180.347 TAO if the integer is rao, and an impossible trillions of TAO if the integer is already whole TAO. BTIS stores the raw integer and labels the unit `tao_balance_integer`. Dividing by 1e9 is a display helper under formula `volume-counter-rao-v1`, justified by the observed magnitude and by `to_u64()` on `TaoBalance`. It is not given a separate authoritative column.

The counter includes swap flow the chain adds there. It is not a substitute for event-level buy and sell volume, because the two code paths are not a full trade blotter (fees, protocol injections, and transfers need their own columns). Candle trade volume comes from events. `volume_counter_delta` is reported beside it.

## Reserves and protocol residual

For an `alpha_amm` bucket:

- `user_buy_tao_net_rao` = sum of `tao_net_rao` over `alpha_buy`
- `user_sell_tao_rao` = sum of `tao_gross_rao` over `alpha_sell`
- `user_net_tao_rao` = buys net minus sell proceeds
- `reserve_delta_tao_rao` = last `tao_reserve_rao` minus first, using snapshots on the bucket boundaries
- `protocol_residual_tao_rao` = `reserve_delta_tao_rao - user_net_tao_rao`

The residual absorbs emission injection, fee TAO that left the reserve, rounding, and any unclassified movement. It is reported on its own. It is not renamed to buy volume. When a boundary snapshot is missing, residual and reserve delta are NULL.

This identity is a check, not a proof that every buy's net TAO entered `SubnetTAO`. The chain comments say the fee leaves the reserve and only the reserve delta is added to `SubnetTAO`. If the identity is off by more than the sum of fees plus 1 rao per trade, a `reserve_reconcile` quality issue is opened. The formula version records that tolerance.

## Emissions

Per block, from dynamic info fields that are wired to storage in the published function:

- `tao_in_emission` → TAO injected toward the pool this block
- `alpha_in_emission` → alpha injected toward the pool
- `alpha_out_emission` → alpha directed to participants

Netuid 1 values at the probe were `63188`, `10634350`, and `1000000000` rao. The emissions documentation describes participant alpha of up to 1 alpha per block at the current halving step and a matching pool injection that is capped. BTIS stores the three storage values and does not recompute the cap. `BlockEmission` at this spec is `1000000000` rao and is stored globally per block, not hardcoded.

`pending_alpha_emission` is an accumulator, not a per-block flow. Deltas of that accumulator are a separate series.

## Liquidity, impact, and executable prices

Pool liquidity in TAO terms for display is the TAO reserve. There is no user LP token in the default configuration described by the staking documentation. `Swap.add_liquidity` and `toggle_user_liquidity` are marked `DEPRECATED` in the SDK call catalog, and `UserLiquidityEnabled` is not a storage item on spec 491. BTIS does not model LP positions.

Price impact for a size `Q` tao-rao is:

`impact = quote.tao_slippage / Q`

using the runtime quote's integer fields. Slippage in the quote is the chain's own field (`tao_slippage`, `alpha_slippage`), not a local approximation. Configured sizes default to 1, 10, 100, and 1,000 TAO, overridable in YAML. Quotes are an analytics job on a schedule, not a per-block call for every size, because each quote is a runtime call. The snapshot stores spot and reserves every block; executable prices are computed from those reserves by calling the runtime at the snapshot height for the configured sizes.

The local closed form from `balancer.rs` is documented here and is not executed as the stored quote. The runtime simulation is the stored one. A unit test may compare the published equation to the runtime on a fixture to detect drift.

Published constant-weight relation, with `x` alpha reserve, `y` TAO reserve, `w1` base weight, `w2` quote weight:

`price = (w1 / w2) * (y / x)`

`w1 + w2 = 1`, and weights are bounded. Selling `Δy` TAO into the pool:

`Δx = x * (1 - (y / (y + Δy)) ^ (w2 / w1))`

## Market cap and FDV

Estimated market cap, TAO: `alpha_outstanding_rao * spot_price_rao / 1e9`, integer division recorded beside the unrounded `NUMERIC` product. This marks outstanding alpha at spot and ignores exit slippage. The SDK says the same about stake valuation.

Estimated market cap, USD: that TAO value times the as-of CoinGecko price. NULL when either input is NULL.

FDV: the emissions documentation says each subnet alpha has a 21 million cap. Phase 01 did not find a storage constant in the generated SDK catalog that returns this cap, so FDV is not computed until Phase 04 either reads a constant or records the cap as an explicit configured parameter with source `docs.bittensor.com emissions`. No silent 21e6 in the calculator.

## Candles

Spot-state OHLC uses `spot_price_rao` of the pool snapshots whose block time falls in the UTC bucket. Open is the first snapshot, close the last, high and low the extrema.

Execution OHLC uses executed TAO-per-alpha of `alpha_buy` and `alpha_sell` only. High and low are the extreme execution ratios. Close is the last execution. VWAP is `sum(tao_net_or_gross) / sum(alpha_gross)` using the buy and sell gross definitions above, in `NUMERIC`.

Empty execution buckets stay NULL rather than falling back to spot.

## Flows and relative strength

Intervals match the candles. `user_net_tao_rao` is the flow. Momentum is the difference from the previous bucket. Acceleration is the difference of momentum. Both are NULL on the first buckets.

Relative subnet strength for a bucket is that subnet's `user_net_tao_rao` divided by the sum across open `alpha_amm` lifecycles. If any open lifecycle lacks a complete event scan for the bucket, the strength column is NULL. A missing subnet must not look like a zero-flow subnet.

Wallet rotation is the set of coldkeys whose `alpha_buy` and `alpha_sell` in the bucket land on different lifecycles. It is stored as counts and rao totals, plus the coldkey list in evidence when the count is under a configured cap (default 100). It is described as observed co-occurrence in a bucket, not as intent.

## Anomaly math

Inputs are the `NUMERIC` series above. Windows are configurable. Defaults, to be confirmed in Phase 11, are a 24-hour rolling window on 5-minute buckets:

- z-score: `(x - mean) / std`, where `mean` and the population `std` come from the previous 30 returns and exclude `x` (approved 2026-11-20, parameter `"baseline": "prior"`). Suppressed when `std = 0`, when fewer than 30 prior points exist, when any of them is NULL, or when fewer than `anomalies.min_active_returns` (default 10) of them are non-zero. A window that includes `x` caps `|z|` at `sqrt(n - 1)`, which is 5.385 for 30 points, so that form cannot reach the critical band
- MAD score: `(x - median) / (1.4826 * MAD)`, same minimum
- percent change against the previous close
- volume ratio against the median execution volume

Log return, used by `btas-regime-v2`: `ln(C_t / C_(t-1))` of consecutive 5-minute spot closes. NULL when either close is missing or not positive.

Severity bands are parameters, not constants baked into code. A suggested starting set is `|z| >= 4` high and `|z| >= 6` critical, stored in YAML.

## Feature timing

A feature row's `as_of_block` may use snapshots and transactions with `block_number <= as_of_block` only. `available_at` is the `inserted_at` of that block for live data, and the block timestamp for historical backfill, with `availability_basis` set to `ingest_time` or `block_time` so a training job can tell them apart. Indicators that need `k` prior buckets are NULL until `k` exist. That NULL is the guard against look-ahead from a short history, and against survivorship: ended lifecycles keep their rows and their `ended_block`.
