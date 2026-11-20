# Historical coverage

Measured 2026-11-19 on production database `btis`, revision `0001_initial_schema`, plus one read-only Finney probe. Amounts that were not stored are absent. They are not zero.

Session timestamps below are UTC. The database session returns `timestamptz` in America/New_York; the block span 11:45:24–12:26:48 in that zone is 16:45:24Z–17:26:48Z. The chain probe of block 9,541,914 returned `2026-11-19T16:45:24+00:00`, which matches the first stored block.

## Chain, not stored

| Height | Hash | `SubnetTAO` netuid 1 | Meaning |
| --- | --- | --- | --- |
| 1,000 | `0xa5e7e4c7728ac6907f892dc0d530f52e7c6192b4f09f76d9dcfb5f53b39042a7` | Storage item not found | A block body can exist without the later pool item |
| 4,920,351 | `0x31a7917b1773378fa5706dc24e244efe4212be186441497c8a3f031f374a9efd` | Present | dTAO-era state is readable through the configured client |
| 9,544,087 | `0x03e3d040a411f454483862ee6ea95a90ab04216687c4f04d76e30e644dd1a646` | Present | Finalized head at probe time. Spec **492**. Not stored |

Genesis hash was not read.

## Production warehouse

| Dataset | Rows | Blocks | Nulls that block a fill | Grade |
| --- | --- | --- | --- | --- |
| `blocks` | 208 | 9,541,914–9,542,121, no gaps, spec 491 only, 0 null parents | None on parent or spec inside this span | Finalized raw headers, about 41 minutes |
| `extrinsics` | 3,630 | Same span | Not decoded into trades | Raw |
| `blockchain_events` | 42,364 | Same span | Stake events are unclassified | Raw |
| `subnets` | 129 | — | — | Identity rows for netuids seen in the window |
| `subnet_lifecycles` | 129 | 128 open `alpha_amm`, 1 open `root`, 0 ended | History before the window was not collected | Window-local |
| `subnet_metadata_history` | 903 | — | — | Not a price |
| `subnet_pool_snapshots` | 25,671 | 199 blocks, 9,541,923–9,542,121, 129 lifecycles | `spot_price_rao` NULL 25,671. `fee_rate` NULL 25,671. Reserves and moving-price bits are filled | Reserves only. Moving price is not spot |
| `subnet_snapshots` | 387 | 9,541,922 (129), 9,541,931 (129), 9,541,948 (129) | The other 205 blocks have no subnet snapshot | Three samples |
| `market_transactions` | 0 | — | No executed price | Absent |
| `market_candles` | 0 | — | No OHLC | Absent |
| `capital_flows` | 0 | — | No flow | Absent |
| `whale_events` | 0 | — | — | Absent |
| `technical_indicators` | 0 | — | — | Absent |
| `alpha_price_history` | 0 | — | — | Absent |
| `tao_price_history` | 0 | — | No TAO/USD | Absent |
| `trading_features` | 0 | — | No `available_at` feature row | Absent |
| `market_anomalies` | 0 | — | — | Absent |
| `subnet_emissions` | 0 | — | — | Absent |
| `wallet_transactions` | 0 | — | — | Absent |
| `system_health` | 0 | — | — | Absent |
| `data_quality_issues` | 0 | — | The spec 491 NULL spot was not recorded as an issue row | Absent |
| `collection_checkpoints` | 1 | `live_blocks` = 9,542,121 | No `analytics_%` checkpoint | Collector stopped |

Stake-like event counts in the raw table: Transfer 1,567, StakeRemoved 412, StakeAdded 376, StakeTransferred 120, StakeSwapped 19, StakeMoved 16, StakeAndHotkeyTransferred 9, StakeLocked 2. None of these are rows in `market_transactions`.

## Not on production

Revision `0003` BTAS tables and revision `0004` schema `btss` are not in database `btis`. They exist empty on `btis_test`.

## What a later backtest may use

- Coverage checks against the 208 raw blocks.
- Constructed fixtures, labeled as fixtures.

What it may not use as if it were observed: spot, fee rate, trade price, candle, flow, feature, regime, signal, or TAO/USD for this warehouse. Those series were not stored.
