# Database design

Target engine: PostgreSQL 14, the version installed on this machine. The design uses declarative range partitioning, `jsonb`, `timestamptz`, and `NUMERIC`, all available in 14. It does not depend on PostgreSQL 15+ features such as `NULL`s-not-distinct unique constraints or `MERGE`.

Database name: `btis`. Schema: `btis`. The tables exist through Alembic. On 2026-11-20 the local cluster on port 5432 was accepting connections. Production `btis` was not migrated by the Phase 03 re-check. The test run used `btis_test`.

## Physical rules

- Timestamps are `timestamptz` stored in UTC.
- Chain quantities that are `u64` or `u128` are `NUMERIC(78, 0)`. PostgreSQL `bigint` cannot hold every `u64` or any full `u128`.
- USD and other provider decimals are `NUMERIC(38, 18)`.
- Ratios that the chain returns as fixed-point bits are stored as the raw bit integer. A generated display column is optional and never the only copy.
- `DOUBLE PRECISION` is forbidden on fact and feature tables.
- Primary keys on a partitioned table include the partition key.
- `blocks` stays unpartitioned so other tables can reference `block_number`. One row per 12 seconds is about 2.6 million rows per year.
- `extrinsics`, `blockchain_events`, snapshots, and `market_transactions` are partitioned by `block_number` ranges of 1,000,000 blocks (about 139 days at 12 seconds).
- Time-bucket tables (`market_candles`, `capital_flows`, `technical_indicators`, `trading_features`) are partitioned by `bucket_start` monthly.
- Idempotent inserts use `INSERT … ON CONFLICT DO NOTHING` on the natural unique key, then a follow-up read when the caller needs the existing id.
- Bulk loads use `COPY` into a same-shape staging table and one `INSERT … SELECT … ON CONFLICT` per chunk, inside the chunk transaction.
- NULL is unobserved. Zero is a real zero. Checks reject negative amounts where the chain type is unsigned.

## Roles

| Role | Rights |
| --- | --- |
| `btis_migrate` | DDL on schema `btis` |
| `btis_writer` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` on data tables |
| `btis_reader` | `SELECT` |

The API uses `btis_reader`. Collectors use `btis_writer`. Alembic uses `btis_migrate`. None of them is a superuser.

## Entity relationship

```mermaid
erDiagram
    blocks ||--o{ extrinsics : contains
    blocks ||--o{ blockchain_events : contains
    extrinsics ||--o{ blockchain_events : emits
    subnet_lifecycles ||--o{ subnet_metadata_history : versions
    subnet_lifecycles ||--o{ subnet_snapshots : snapshots
    subnet_lifecycles ||--o{ subnet_pool_snapshots : pools
    subnet_lifecycles ||--o{ alpha_price_history : prices
    subnet_lifecycles ||--o{ market_transactions : trades
    subnet_lifecycles ||--o{ market_candles : candles
    subnet_lifecycles ||--o{ capital_flows : flows
    subnet_lifecycles ||--o{ subnet_emissions : emissions
    wallet_addresses ||--o{ wallet_transactions : moves
    wallet_addresses ||--o{ wallet_balance_snapshots : balances
    wallet_addresses ||--o{ wallet_stake_positions : positions
    wallet_addresses ||--o{ whale_events : flags
    market_transactions ||--o{ whale_events : evidence
    subnet_lifecycles ||--o{ market_anomalies : signals
    subnet_lifecycles ||--o{ technical_indicators : indicators
    subnet_lifecycles ||--o{ trading_features : features
    collection_jobs ||--o{ data_quality_reports : reports
    blocks {
        bigint block_number PK
        text block_hash UK
        timestamptz block_time
    }
    subnet_lifecycles {
        bigint id PK
        int netuid
        bigint registered_at_block
    }
```

## Chain tables

### blocks

One row per finalized block the collector has accepted.

| Column | Type | Notes |
| --- | --- | --- |
| `block_number` | `bigint` PK | |
| `block_hash` | `text` UNIQUE | `0x` hex |
| `parent_hash` | `text` NOT NULL | |
| `state_root` | `text` | |
| `extrinsics_root` | `text` | |
| `block_time` | `timestamptz` NOT NULL | From `Timestamp.set`, milliseconds |
| `spec_version` | `integer` NOT NULL | |
| `extrinsic_count` | `integer` NOT NULL | |
| `event_count` | `integer` NOT NULL | |
| `source` | `text` NOT NULL | `live` or `backfill` |
| `inserted_at` | `timestamptz` NOT NULL | Collector clock |

Index: `(block_time)`.

### extrinsics

PK `(block_number, extrinsic_index)`. FK `block_number` → `blocks`.

| Column | Type | Notes |
| --- | --- | --- |
| `extrinsic_index` | `integer` | |
| `extrinsic_hash` | `text` | May be null if undecodable |
| `module` | `text` | Outer call module |
| `function` | `text` | Outer call function |
| `signer` | `text` | SS58 when signed |
| `success` | `boolean` | From `ExtrinsicSuccess` / `ExtrinsicFailed` |
| `fee_rao` | `numeric(78,0)` | From `TransactionFeePaid.actual_fee` when present |
| `tip_rao` | `numeric(78,0)` | |
| `call_json` | `jsonb` | Decoded call, including nested calls |
| `decode_status` | `text` | `decoded`, `undecodable` |

Unique `(extrinsic_hash)` where hash is not null, per block is already in the PK. A hash can theoretically repeat only across a reorg we have already removed. Global unique on hash is safe for finalized history.

Indexes: `(module, function, block_number)`, `(signer, block_number)`.

### blockchain_events

PK `(block_number, event_index)`.

| Column | Type | Notes |
| --- | --- | --- |
| `event_index` | `integer` | Chain index inside the block |
| `extrinsic_index` | `integer` | NULL for initialization and finalization phases |
| `phase` | `text` NOT NULL | |
| `module` | `text` NOT NULL | |
| `event_name` | `text` NOT NULL | |
| `attributes` | `jsonb` NOT NULL | Raw decoded attributes |
| `attribute_shape` | `text` NOT NULL | `tuple` or `named` |
| `topics` | `jsonb` | |

Indexes: `(module, event_name, block_number)`, `(extrinsic_index, block_number)`.

## Subnet tables

### subnet_lifecycles

PK `id`. Unique `(netuid, registered_at_block)`.

| Column | Type | Notes |
| --- | --- | --- |
| `netuid` | `integer` NOT NULL | |
| `registered_at_block` | `bigint` NOT NULL | `NetworkRegisteredAt`. Root is 0 |
| `mechanism` | `smallint` | 0 root-style, 1 dynamic AMM. Verified for 0 and 1 |
| `market_kind` | `text` NOT NULL | `root` or `alpha_amm` |
| `first_seen_block` | `bigint` NOT NULL | First block BTIS observed it |
| `ended_block` | `bigint` | Set when missing from `NetworksAdded` |
| `end_reason` | `text` | `absent_from_networks_added` or a later verified reason |
| `owner_coldkey` | `text` | Current owner, also historized below |
| `owner_hotkey` | `text` | |

A partial unique index on `(netuid) WHERE ended_block IS NULL` enforces one open lifecycle per netuid.

### subnets

Current projection, one row per open lifecycle, unique `netuid`. Rebuilt from the lifecycle and the latest snapshot so API reads stay simple. It is a materialized current-state table updated in the discovery transaction, not an independent source of history.

### subnet_metadata_history

PK `(lifecycle_id, block_number, field_name)`. Stores previous and new values when symbol, identity, owner, tempo, mechanism, or hyperparameter document changes. `hyperparameters` is one field whose value is the full v3 document.

### subnet_snapshots

Operational snapshot at a block: neuron count, tempo, burn rao, emission enabled, registration cost rao, prune signal, `spec_version`. PK `(block_number, lifecycle_id)`.

### subnet_pool_snapshots

PK `(block_number, lifecycle_id)`.

| Column | Type | Source |
| --- | --- | --- |
| `tao_reserve_rao` | `numeric(78,0)` | `SubnetTAO` / dynamic `tao_in` |
| `alpha_reserve_rao` | `numeric(78,0)` | `SubnetAlphaIn` |
| `alpha_outstanding_rao` | `numeric(78,0)` | `SubnetAlphaOut` |
| `tao_in_emission_rao` | `numeric(78,0)` | per-block injection, not the reserve |
| `alpha_in_emission_rao` | `numeric(78,0)` | |
| `alpha_out_emission_rao` | `numeric(78,0)` | |
| `pending_alpha_emission_rao` | `numeric(78,0)` | |
| `pending_root_emission_rao` | `numeric(78,0)` | |
| `volume_counter` | `numeric(78,0)` | raw `SubnetVolume` u128 |
| `moving_price_bits` | `numeric(78,0)` | I96F32 bits |
| `gamma_price_bits` | `numeric(78,0)` | NULL when the storage item is absent |
| `quote_weight_bits` | `numeric(78,0)` | `Swap.SwapBalancer.quote` |
| `fee_rate` | `integer` | `Swap.FeeRate` u16 |
| `spot_price_rao` | `numeric(78,0)` | runtime `current_alpha_price` integer |
| `dynamic_info` | `jsonb` | full raw runtime object |

`spot_price_rao` is the authoritative Alpha/TAO price. The reserve ratio is a reconciliation input computed in analytics, not a second stored price, except inside `data_quality_issues` when it diverges.

## Market tables

### alpha_price_history

PK `(block_number, lifecycle_id)`. `price_rao_per_alpha` is the runtime integer. `price_tao_per_alpha` is `NUMERIC` generated as `price_rao_per_alpha / 1e9` for readers, with the scale `1000000000` stored as a constant in the migration comment. Root's verified value is `1000000000` (1 TAO per TAO).

### tao_price_history

PK `(provider, observed_at)`.

| Column | Type | Notes |
| --- | --- | --- |
| `provider` | `text` | `coingecko` |
| `observed_at` | `timestamptz` | Provider timestamp |
| `price_usd` | `numeric(38,18)` | |
| `market_cap_usd` | `numeric(38,18)` | Provider's TAO figure, not a subnet cap |
| `volume_usd` | `numeric(38,18)` | Provider's exchange volume |
| `retrieved_at` | `timestamptz` | |
| `raw` | `jsonb` | |

This table is not partitioned at first. CoinGecko demo granularity is 5-minute for a 1-day window and coarser for longer windows.

### market_transactions

Execution facts. PK `(block_number, event_index)`.

`tx_type` is one of `alpha_buy`, `alpha_sell`, `root_stake_add`, `root_stake_remove`, `stake_transfer`. Buys and sells exist only for `alpha_amm` lifecycles and only from `StakeAdded` and `StakeRemoved`. Transfers use the transfer events and have NULL price-impact fields.

Amounts:

| Column | Meaning |
| --- | --- |
| `tao_rao` | Event tao field, raw |
| `alpha_rao` | Event alpha field, raw |
| `fee_rao` | Event fee field, raw |
| `tao_gross_rao` | Derived, formula versioned |
| `alpha_gross_rao` | Derived, formula versioned |
| `spot_price_rao` | Pool spot at this block, joined in analytics if not yet known at insert |
| `formula_version` | `stake-event-spec491-v1` until the next checked runtime |

Signer coldkey and hotkey are columns, indexed. `evidence_event_id` points at `blockchain_events`.

### market_candles

PK `(candle_basis, interval, bucket_start, lifecycle_id)`.

`candle_basis` is `spot_state` or `executed_trade`.

| Basis | OHLC source | Volume |
| --- | --- | --- |
| `spot_state` | `spot_price_rao` inside the UTC bucket | NULL. A separate `volume_counter_delta` holds the raw counter change |
| `executed_trade` | Gross TAO/alpha execution prices of `alpha_buy` and `alpha_sell` | Buy, sell, and total in rao |

`trade_count` is 0 on an empty execution bucket that we still materialize, and the OHLC columns are NULL. We do not copy the spot close into an execution candle.

Intervals: `1m`, `5m`, `15m`, `1h`, `4h`, `24h`, `7d`, `30d`. Buckets are UTC floors. A 1-minute bucket spans five 12-second blocks when timestamps stay aligned, and the timestamp column remains the chain timestamp when a block carries a 1-millisecond residue (observed on the 180-day sample).

## Wallet tables

### wallet_addresses

PK `ss58`. `first_seen_block`, `last_seen_block`. No owner cluster id.

### wallet_balance_snapshots

PK `(block_number, ss58)`. Free TAO from `Balances.Account` / the SDK balance read, in rao. Taken for addresses that appear in the watched set or in a whale event, not for every account on the chain.

### wallet_transactions

PK `(block_number, event_index)`. TAO transfers from `Balances.Transfer` with `from`, `to`, `amount` as verified live. Fee rows from `TransactionFeePaid` stay on `extrinsics` and are not duplicated as transfers.

### wallet_stake_positions

PK `(block_number, coldkey, hotkey, lifecycle_id)`. Populated for coldkeys that crossed a whale threshold or sit on a configured watchlist. The amount is alpha rao, or TAO rao when the lifecycle is root. `spot_value_rao` is a marked estimate that excludes exit slippage, matching the SDK's own description of `stake_value_for_coldkey`.

## Analytics tables

### capital_flows

PK `(lifecycle_id, interval, bucket_start)`.

All rao columns are `NUMERIC(78,0)` and nullable when the inputs were missing.

- `user_buy_tao_rao`, `user_sell_tao_rao`, `user_net_tao_rao`
- `user_buy_alpha_rao`, `user_sell_alpha_rao`
- `root_stake_tao_rao` for root only
- `transfer_tao_equivalent_rao` from non-swap stake transfer events
- `reserve_delta_tao_rao`
- `protocol_residual_tao_rao` = reserve delta minus the user swap reserve effect documented in the calculation note
- `emission_tao_in_rao`, `emission_alpha_in_rao`, `emission_alpha_out_rao`
- `formula_version`

Relative strength and wallet rotation are additional nullable columns computed only when every subnet in the bucket has a snapshot. Otherwise they stay NULL and the report records incomplete coverage.

### subnet_emissions

PK `(block_number, lifecycle_id)`. The per-block emission fields copied from the pool snapshot, plus event-sourced distribution when an event such as `IncentiveAlphaEmittedToMiners` is present. The dynamic-info `emission` field is stored inside `dynamic_info` and is not copied into this table: on spec 491 the runtime sets it to 0.

### technical_indicators

PK `(lifecycle_id, interval, bucket_start, indicator, parameter_set)`.

`indicator` examples: `sma`, `ema`, `rsi`, `macd`, `bollinger`, `atr`, `vwap`. `value` is `NUMERIC`. `vwap` is NULL when no execution candle exists. `parameter_set` is a canonical JSON string so two window lengths do not collide.

### whale_events

PK `id`. Unique `(detector, block_number, event_index, threshold_name)` to dedupe.

Columns required by the specification: wallet, lifecycle, transaction identity, block, timestamp, type, amounts, value, reason, severity, evidence jsonb. `threshold_name` and `threshold_value` sit beside `reason`.

### market_anomalies

PK `id`. Unique `(detector, lifecycle_id, bucket_start, method)`.

`method`, `parameters jsonb`, `observed_value numeric`, `threshold numeric`, `severity`, `opened_at`, `evidence jsonb`, `status` (`open`, `superseded`).

### trading_features

PK `(lifecycle_id, interval, as_of_block, feature_version)`.

Wide `NUMERIC` columns for the feature list in the master specification, plus `available_at timestamptz`, `source_max_block`, and `quality_flags text[]`. A column stays NULL when its input is NULL. Arrays of flags name the missing inputs.

### collection_checkpoints

PK `(stream)`. `stream` examples: `live_blocks`, `analytics_trades`, `analytics_features`, `backfill_blocks`. Columns: `last_block`, `last_hash`, `spec_version`, `updated_at`. The live checkpoint row is updated in the same transaction as the block insert.

### runtime_upgrades

PK `id`. Unique `code_updated_block` and unique `first_block`, both referencing `blocks`. Checks: at least one of the two is set; `first_block` and `to_spec` are set together; when both blocks are set, `first_block = code_updated_block + 1`. A rewind deletes rows above the kept block and reopens a row whose `first_block` was removed. Migration `0010_runtime_upgrades`.

### collection_jobs

PK `id`. Source, kind, start block, end block, cursor, status (`queued`, `running`, `paused`, `completed`, `blocked`), attempt count, next_run_at, last_error, rate limit snapshot.

### data_quality_reports

PK `id`. Job or stream, window start and end, created_at, counts of missing, duplicate, stale, conflicting, and unsupported rows.

### data_quality_issues

Child of a report, or of a stream when the issue is found online. This table is the quarantine. The master table list names `data_quality_reports`; issues are stored separately so one report can cover many bad rows without a giant JSON document.

Columns: `report_id` nullable, `block_number` nullable, `object_type`, `object_key`, `issue_code`, `severity`, `raw jsonb`, `status` (`quarantined`, `resolved`, `ignored`), `detail`.

Invalid facts are not inserted into the typed market tables. Their raw event row remains, because the raw event is what the chain emitted. Quarantine means "excluded from analytics."

### system_health

PK `(process, sampled_at)`. Lag, heights, error class, CPU, RSS bytes, disk free bytes, database ok, chain ok.

## Integrity notes

- Reloading a finalized block is a no-op because of primary keys.
- Rewind deletes facts with `block_number` greater than the fork point for the affected stream, then resets the checkpoint. Derived tables for those blocks are deleted in the same maintenance transaction.
- Analytics never updates a raw amount. Corrections are new `formula_version` rows.
- Foreign keys to `blocks` are declared on partitioned children as `block_number` references. PostgreSQL allows a foreign key from a partitioned table to a unique key on a regular table.
- `ON DELETE CASCADE` is not used from `blocks`. Retention is explicit, through partition detach, so a mistake cannot erase events by deleting one block row.
