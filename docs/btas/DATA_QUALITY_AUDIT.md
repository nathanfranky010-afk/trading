# BTAS data-quality audit

Phase 01 measurements below are the read-only queries against `btis_test` after the analytics pass that finished at 2026-11-22 03:16:53 UTC. Phase 02 code, written afterward, applies the Z-score floor, wires the unused whale thresholds, and splits dashboard labels. Those stored rows were not recomputed, so the counts in this report still describe the database. Production `btis` was not opened. Chain calls were not repeated: reconciliation is between stored events, trades, and quality issues.

## Scope that was measured

| Item | Value |
| --- | --- |
| Blocks | 9,549,351–9,555,569 (6,219 blocks, about 20.73 hours) |
| Specs | 492 × 59 (through 9,549,409), then 493 × 6,160 |
| Live checkpoint | 9,555,569, hash matches that block |
| Pool snapshots | 802,251 rows, 129 lifecycles, 0 duplicate `(block, lifecycle)` keys, 0 NULL spots |
| Analytics checkpoints | trades, candles, flows, whales, anomalies, market overview, subnet analysis all at 9,555,569 |
| Regimes, correlations, scores | `insufficient_history`, 0 stored rows |

`runtime_upgrades` has 0 rows for this span. Blocks 9,549,410–412 stay labeled spec 493 by the earlier decision. Stake and transfer items BTIS reads are the same across specs 491–493, and the stored formula versions follow the block spec.

## What the dashboard is showing

The headline **7 / 10** counts `PASS_STREAMS` in `app/api/dashboard.py`. A pass counts when its last status is `processed` or `up_to_date`, or when a checkpoint exists and no status row was written.

The seven current passes are market overview, subnet analysis, trades, candles, capital flow, whales, and anomalies.

The three incomplete passes are **regimes, correlations, and scores**. Their status is `insufficient_history`. Liquidity is a fourth, separate gap: it is not one of the ten passes, and no `analytics_liquidity` checkpoint exists.

The word **withheld** on the page is `tao(None)` and `when(None)` in `app/api/layout.py`. Every SQL NULL is rendered with that word. An empty execution candle, an unscanned flow, and a missing timestamp all look the same.

The page is capped by `main{max-width:1200px}` in `app/api/layout.py`. That is the unused desktop width.

## 1. Runtime 493 decoding

Stored trades use the spec that executed the block:

| Formula | Rows |
| --- | --- |
| `stake-event-spec493-v1` | 13,086 |
| `stake-event-spec492-v1` | 134 |

Every `StakeAdded` and `StakeRemoved` in the span is accounted for:

| Stored object | Count |
| --- | --- |
| StakeAdded + StakeRemoved | 15,423 |
| `market_transactions` | 13,220 |
| `fee_identity` quarantines | 2,203 |
| Sum of trades and quarantines | 15,423 |

No stake add or remove was dropped. Other decoded events in the same span: Balances.Transfer 45,371, StakeTransferred 929, StakeMoved 848, StakeSwapped 626, StakeAndHotkeyTransferred 250. Those are the companion events the transfer classifier already uses.

Trade types: alpha_sell 7,158, alpha_buy 3,379, stake_transfer 1,673, root_stake_add 716, root_stake_remove 294. Every trade row has a spot price. The largest alpha buy or sell is 415.05 TAO. Root adds reach 2,875.77 TAO and sit outside Alpha volume, as `docs/MARKET_CALCULATIONS.md` specifies.

## 2. Spot price path

`assemble` in `app/collectors/blocks/service.py` calls `market.alpha_prices_rao(height)` and stores `prices.get(netuid)` on the pool snapshot. `store.py` writes that integer into `subnet_pool_snapshots.spot_price_rao`. Candles read those integers in block order (`app/analytics/pipeline.py` `_candles`, `app/processing/candles.py` `spot_candle`). If a bucket is missing a snapshot or any spot is NULL, the spot candle is stored all NULL. In this span that rule did not fire: all 31,616 five-minute spot candles have a price.

The prices are sticky, and that stickiness is in the stored chain state:

| Measurement | Result |
| --- | --- |
| Successive pool rows with the same spot | 605,577 / 802,122 (75.5%) |
| Distinct spot values | 186,251 |
| 5m spot candles with open = high = low = close | 17,259 / 31,616 (54.6%) |
| Successive 5m closes exactly equal | 16,993 / 31,488 (54.0%) |
| 5m spot candles with a NULL price | 0 |

A quiet subnet therefore prints identical candles because the runtime spot did not change inside the bucket. Where the spot does move, the move is often tens of rao. On lifecycle 40 the five-minute closes walked from 7,079,598 rao to 7,080,408 rao in steps of about 23 rao (0.007079598 TAO to 0.007080408 TAO) before the drop described below. Those candles are not copies of one snapshot. A narrow column makes the last digits easy to miss.

Execution price is separate and is not a column on `market_transactions`. `_trade` rebuilds it as `(tao_net * 1e9) // alpha` for a buy and `(tao_out * 1e9) // alpha_gross` for a sell. Spot OHLC never uses that ratio.

## 3. Repeated snapshots

There are no duplicate pool keys. Each stored block has one snapshot per lifecycle. Identical consecutive candles are equal spot values, not replayed rows.

## 4. Executed trade values

Five-minute `executed_trade` candles:

| Measurement | Count |
| --- | --- |
| Rows | 31,616 |
| NULL buy and sell (no priced trade in the bucket) | 27,330 |
| `trade_count > 0` | 4,286 |
| Trades present and volume NULL | 0 |

When a classified alpha buy or sell exists, its TAO and alpha are stored. The dashboard still prints **withheld** for the 27,330 empty buckets, because `execution_candle` returns NULL volume when the bucket has no priced trade and `tao(None)` always says withheld. That NULL means “no classified trade in this bucket.” It is a different fact from a quarantined event.

The 2,203 fee quarantines never become trades, so their TAO is absent from those candles. The empty-bucket label and the quarantine are two separate reasons a cell can look blank.

## 5. Fee identity

`docs/MARKET_CALCULATIONS.md` quarantines a stake event when `fee_paid` is not `(gross_input_rao * fee_rate) // 65535`. Every pool snapshot in this span has `fee_rate = 33`.

| Quarantine detail | Count |
| --- | --- |
| Observed fee is 0 | 2,142 |
| Observed fee is not 0 | 61 |

The documented fee-0 path is a stake move between keys, stored as `stake_transfer` only when the same extrinsic also contains StakeTransferred, StakeMoved, StakeSwapped, or StakeAndHotkeyTransferred. A fee of 0 without that companion fails the identity and is quarantined. The 1,673 `stake_transfer` rows are the events that had the companion. The 2,142 are the events that did not. Leaving them out of volume is the fail-closed rule already written down.

The 61 non-zero failures are the same shape as `fee 50354 != (50000762 * 33) // 65535`. The identity expects 25,177, and 50,354 is exactly twice that. The field order is consistent with the documented tuple; the fee is not the documented single floor-division. They stay quarantined. No new fee formula is proposed.

One quarantined stake event puts its lifecycle into `_unclassified` for that block range, and `build_flows` then stores a NULL flow for that lifecycle and bucket. That is why 1,078 of the five-minute flow rows are NULL.

## 6. Capital flow

Five-minute `capital_flows` (31,616 rows, one per lifecycle per closed bucket):

| `user_net_tao_rao` | Rows |
| --- | --- |
| 0 | 26,933 |
| non-zero | 3,605 |
| NULL | 1,078 |

Sum of user buys: 22,314.67 TAO. Sum of user sells: 29,743.90 TAO. A scanned bucket with no alpha buy or sell stores a real zero (`app/processing/flows.py`). The zeros on the page are those rows. The NULL rows are the unscanned buckets from the quarantines above, and the page labels them withheld. Coverage of the zero rows is complete for classified trades. Coverage of the NULL rows is explicitly incomplete.

## 7. Whales

205 whale rows are stored: 101 large sells, 73 large buys, 31 large transfers. The transfers have `lifecycle_id` NULL, so a subnet filter hides all of them. Buys and sells touch 24 of 129 lifecycles.

The whale pass calls `buy_hits` and `sell_hits` with the block’s TAO reserve only (`app/analytics/pipeline.py`). Those functions apply two tests:

- absolute size ≥ 1,000 TAO
- size ≥ 1% of that block’s TAO reserve

No alpha buy or sell in this span reaches 1,000 TAO (maximum 415.05). Of 10,537 alpha trades joined to a positive reserve, 174 are at least 1% of the reserve. `config/base.yaml` also sets `percentile: "0.99"` and `price_impact: "0.02"`, and `threshold_hits` can apply both, but the pass never passes a history or a price impact. Those two thresholds do not fire.

A subnet whose trades stay under both live thresholds, or a filter that excludes NULL-lifecycle transfers, shows an empty whale table. The records exist for the 24 lifecycles and for the 31 transfers.

## 8. Extreme Z-score

370 anomaly rows are stored. The stored distribution of `observed_value` runs from −14,593.48 to 2,838.38. The median of stored rows is −5.53. Only rows with |z| ≥ 4 are written, so that median is the median of shocks, not of all returns.

The most negative row is lifecycle 40, bucket 2026-11-20 18:45 America/New_York, severity critical, evidence `{"points": 31}`. The 31 five-minute closes before it drift upward by about 23 rao per bucket, from 7,079,598 to 7,080,408. The scored close is 7,064,562. The raw move is −15,846 rao, about −0.224%.

`prior_zscore` divides that return by the population standard deviation of the previous 30 returns, and the current return is outside the baseline, so |z| has no ceiling. Those 30 returns are a near-constant drift of about 3×10⁻⁶. Their standard deviation is on the order of 1.5×10⁻⁷, reconstructed as `|return − mean| / 14593`. The window length, the non-zero-return count, and the timestamps are valid: `min_points` is 30 and `min_active_returns` is 10, and this row has 31 points. Variance is not zero, so the function does not return NULL. The price drop is in the candles. The Z-score is the division by a near-zero baseline, which the current function is specified to do.

A NULL price inside the window does not produce a Z-score. It writes a `missing_price` quarantine and no anomaly row. This span has 256 of those quarantines.

## 9. Score history coverage

`_short` reports `needs {buckets + 1} closed 5m buckets`. For the configured 24h lookback, `_buckets("24h")` is 288, plus the base bucket, so the message is **289 closed 5-minute buckets**.

Stored closed 5-minute spot buckets with a price: **247**. Regimes and scores use that 24h lookback. Correlations use the shortest configured window, which is also 24h at 5m. All three return `insufficient_history` and store no rows. The copy in `PENDING_METHODS` still says `btas.scoring`, `btas.regime`, and `btas.correlation` are unset. `config/base.yaml` sets all three. The live reason is the bucket count, not a missing config block.

247 buckets is the whole collected span (about 20.73 hours). Reaching 289 needs about 3.5 more hours of stored finalized blocks, or a reviewed backfill of blocks before 9,549,351. Neither is started here.

## 10. Liquidity

`quotes.sizes_tao` is `[1, 10, 100, 1000]`. `btas.quote_sizes_tao` is `[]`. The dashboard text already says those lists differ and that no pass stores runtime quotes. There is no liquidity checkpoint. No quote was invented to fill the panel.

The verified method, already written in `docs/MARKET_CALCULATIONS.md`, is a read-only runtime quote at an approved size list. Constant-product and balancer formulas stay out of the code. Choosing the size list is a configuration decision and is not made in this audit.

## Root causes

1. **7 / 10.** Regimes, correlations, and scores stop because 247 closed 5-minute buckets are stored and the 24h methods require 289. The other seven passes completed through block 9,555,569.
2. **Identical candles.** Three quarters of successive pool spots are unchanged on chain, and 54% of successive 5-minute closes are exactly equal. Spot candles with prices are complete. The moves that exist are often a few tens of rao.
3. **Withheld execution values.** 4,286 five-minute execution candles have real volume. The other 27,330 are NULL because the bucket has no priced alpha trade, and the page labels every NULL withheld. Fee-identity quarantines remove 2,203 stake events from volume on top of that.
4. **Zero capital flow.** 26,933 five-minute nets are a scanned sum of zero. 3,605 are non-zero and sum to real TAO. 1,078 are NULL because a lifecycle in that bucket had an unclassified stake event.
5. **Empty whales for a filter.** Detection stored 205 rows. Subnet filters hide the 31 transfers. Alpha trades are tested only against 1,000 TAO and 1% of reserve. The percentile and price-impact settings are unused. Most subnets have no row that passes the two live tests.
6. **Extreme Z.** Lifecycle 40’s −0.224% close is real. The Z-score divides it by the standard deviation of a nearly flat prior drift. The function has no floor on that deviation.
7. **Score history.** The coverage gate is 289 closed 5-minute buckets. 247 are stored.
8. **Liquidity.** Quote sizes are unresolved, so no pass runs. This is not one of the three incomplete analytics passes.
9. **Layout.** `max-width: 1200px` on `main`.

No measured defect rewrites a present spot, a present execution price, or a scanned flow into a false zero. The zeros that are displayed are scanned empty books. The blanks that are labeled withheld mix three different facts: no trade in the bucket, an unscanned flow, and a missing timestamp.

## Proposed changes, after approval

### Phase 02 — processing and labels

Keep the fee identity, the NULL-for-unscanned flow, and the empty execution candle as NULL. Do not store zero for a bucket that had no trade.

- In the research pages, render three labels from the existing columns: **no trades** when an execution candle has NULL volume and the bucket was built, **withheld** when a flow row is the unscanned NULL row or a quality issue explains the gap, and **0** only when the stored integer is zero. Files: `app/api/layout.py`, `app/api/dashboard.py`.
- Show the quarantine counts (`fee_identity`, `missing_price`) next to volume and flow so a withheld cell names its reason. Read from `data_quality_issues`. No reclassification of the 2,142 fee-0 events and no new fee formula.
- On anomalies, store the raw return in `evidence` and suppress a Z-score when the prior population standard deviation is below an approved floor. The proposed floor is `1e-5` in return units (one basis point). The lifecycle-40 score would be suppressed, and the −0.224% return would remain visible. A variance of exactly zero already yields NULL. Files: `app/processing/anomalies.py`, anomaly tests.
- Pass stored `price_impact` into the whale hit test, and pass a per-lifecycle trade-size history into the percentile test, using the thresholds already in `config/base.yaml`. Do not change 1,000 TAO or 1%. Files: `app/analytics/pipeline.py`, `app/processing/wallets.py`.
- Leave liquidity unimplemented until one size list is chosen. The proposal is `btas.quote_sizes_tao: [1, 10, 100, 1000]`, matching `quotes.sizes_tao`, with quotes read from the runtime and stored as integers. No constant-product code.
- Do not lower the 289-bucket score gate. More history comes from continued test-mode collection or an approved backfill before 9,549,351. This audit does not start either.

### Phase 03 — dashboard

Keep the research app, its routes, and its server-rendered pages. Change the shell and the analytics page:

- Remove the 1200px cap and use the viewport width, with compact nav (`app/api/layout.py`).
- System health, latest collected block, runtime spec, and data freshness from `collection_checkpoints` and `system_health`.
- Subnet filter kept. Spot candles as a candlestick series from `market_candles` where `candle_basis = spot_state`. Execution volume from `executed_trade`. Capital flow from `capital_flows`, with zero and NULL drawn differently. Reserve history from `subnet_pool_snapshots`.
- Rankings, whale table, anomaly table, and score history bound to the same rows, with the coverage sentence (247 stored, 289 required) on the score panel.
- Pass status for all ten streams, plus the liquidity “not configured” state.
- Configurable refresh by reloading the current filters. Empty, stale, withheld, and error states use the labels from Phase 02.
- Display grouped TAO while the tooltip and the database keep integer rao. No synthetic prices.

### Files

| Change | Files |
| --- | --- |
| Empty vs withheld vs zero labels | `app/api/layout.py`, `app/api/dashboard.py` |
| Z-score floor and raw return | `app/processing/anomalies.py`, `tests/test_anomalies.py` (or the existing anomaly test module) |
| Whale percentile and price impact | `app/analytics/pipeline.py`, `app/processing/wallets.py`, whale tests |
| Quote-size decision only | `config/base.yaml` after the size list is approved; liquidity pass is a later change |
| Full-width layout and charts | `app/api/layout.py`, `app/api/dashboard.py` |
| This audit | `docs/btas/DATA_QUALITY_AUDIT.md` |

Schema, collectors, fee identity, and `execution_enabled` stay as they are.

## Acceptance criteria

1. A read of `btis_test` still shows 15,423 stake add/remove events equal to trades plus `fee_identity` quarantines, and spec 493 trades still use `stake-event-spec493-v1`.
2. Five-minute spot candles with a stored price still match open/high/low/close of the pool spots in that bucket. A bucket with a missing snapshot still stores NULL prices.
3. An execution candle with `trade_count > 0` shows the stored TAO totals. An execution candle with NULL volume renders **no trades**. A flow row with integer 0 renders **0**. A flow row with NULL renders **withheld** and names the quarantine when one exists.
4. Sum of stored user buy TAO and user sell TAO on scanned five-minute flows stays 22,314.67 and 29,743.90 for this span, until new blocks are collected.
5. Whale rows still include the 31 transfers. A subnet filter says that transfers are chain-wide. After the wiring change, a trade at or above the 99th percentile of its lifecycle’s stored sizes, or with `price_impact >= 0.02`, is stored, and a trade under 1,000 TAO and under 1% of reserve with neither of those hits is not.
6. The lifecycle-40 bucket still shows a return of about −0.224%. With the one-basis-point floor, that row does not store a Z-score. A window whose prior standard deviation is 0 still stores nothing. A window with a NULL price still stores `missing_price` and no Z-score.
7. Regimes, correlations, and scores remain `insufficient_history` while closed 5-minute buckets are below 289, and they store rows only after a real pass crosses that count.
8. Liquidity stays “not configured” until the size list is approved. No quote row is inserted before that.
9. The analytics page at a desktop width above 1400px uses that width. Refresh, subnet filter, and the seven existing passes still render from `btis_test` with no fabricated market values.
10. Existing tests stay at their current assertions. New tests cover the label split, the Z-score floor, and the whale threshold wiring. `execution_enabled` remains false.
