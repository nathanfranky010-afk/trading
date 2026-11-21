# Data dictionary

Units apply everywhere: `*_rao` and `volume_counter` are `NUMERIC(78,0)` chain integers. `*_usd` is `NUMERIC(38,18)`. Timestamps are UTC `timestamptz`. NULL means unobserved. This dictionary lists logical columns. Physical keys and partition keys are in [DATABASE_DESIGN.md](DATABASE_DESIGN.md).

## blocks

| Column | Meaning |
| --- | --- |
| `block_number` | Finalized height |
| `block_hash` | Block hash, `0x` prefixed |
| `parent_hash` | Parent hash from the header |
| `state_root` | Header state root |
| `extrinsics_root` | Header extrinsics root |
| `block_time` | `Timestamp.set` inherent, UTC |
| `spec_version` | Runtime spec at this block |
| `extrinsic_count` | Decoded list length, including undecodable placeholders |
| `event_count` | `System.Events` length |
| `source` | `live` or `backfill` |
| `inserted_at` | When BTIS committed the row |

## extrinsics

| Column | Meaning |
| --- | --- |
| `extrinsic_index` | Index in the block |
| `extrinsic_hash` | Hash from the decoded extrinsic, NULL if undecodable |
| `module` | Outer `call_module` |
| `function` | Outer `call_function` |
| `signer` | SS58 signer when the extrinsic is signed. NULL for an address with no SS58 form, such as `MultiAddress::Raw`; `call_json.signer_address` keeps that address |
| `success` | True on `ExtrinsicSuccess`, false on `ExtrinsicFailed`, NULL if neither event was found |
| `fee_rao` | `TransactionFeePaid.actual_fee` |
| `tip_rao` | `TransactionFeePaid.tip` |
| `call_json` | Decoded call tree |
| `decode_status` | `decoded` or `undecodable` |

## blockchain_events

| Column | Meaning |
| --- | --- |
| `event_index` | Index in `System.Events` |
| `extrinsic_index` | Extrinsic phase index, NULL for inherent phases |
| `phase` | Phase name |
| `module` | `module_id` |
| `event_name` | `event_id` |
| `attributes` | Raw attributes, tuple JSON or object |
| `attribute_shape` | `tuple` or `named` |
| `topics` | Event topics |

## subnet_lifecycles

| Column | Meaning |
| --- | --- |
| `id` | Surrogate lifecycle id. All history points here, not at a bare netuid |
| `netuid` | Chain netuid. Reusable across lifecycles |
| `registered_at_block` | `NetworkRegisteredAt` |
| `mechanism` | `SubnetMechanism` |
| `market_kind` | `root` or `alpha_amm` |
| `first_seen_block` | First block this process observed the lifecycle |
| `ended_block` | Block where it left `NetworksAdded` |
| `end_reason` | Why it was closed |
| `owner_coldkey` | Latest owner coldkey |
| `owner_hotkey` | Latest owner hotkey |

## subnets

Current open lifecycle only. Columns mirror the latest snapshot needed by the API: `netuid`, `lifecycle_id`, `name`, `symbol`, `market_kind`, `tempo`, `neuron_count`, `spot_price_rao`, `tao_reserve_rao`, `alpha_reserve_rao`, `as_of_block`. History lives in the snapshot and metadata tables.

## subnet_metadata_history

| Column | Meaning |
| --- | --- |
| `field_name` | `symbol`, `identity`, `owner_coldkey`, `owner_hotkey`, `tempo`, `mechanism`, `hyperparameters` |
| `old_value` | Previous JSON value |
| `new_value` | New JSON value |
| `block_number` | Block of the change |

## subnet_snapshots

| Column | Meaning |
| --- | --- |
| `neuron_count` | `SubnetworkN`, the chain's neuron count, not a count of distinct coldkeys |
| `tempo` | Tempo in blocks |
| `burn_rao` | Registration burn |
| `registration_cost_rao` | `get_network_registration_cost` when collected |
| `emission_enabled` | `SubnetEmissionEnabled` when present |
| `prune_signal` | Raw `get_subnet_to_prune` value stored globally, not as a per-subnet fact that the subnet ended |

`prune_signal` is a chain-level sample on `subnet_snapshots` only for the netuid it names, with `signal_kind=prune_candidate`. It does not set `ended_block`.

## subnet_pool_snapshots

| Column | Meaning |
| --- | --- |
| `tao_reserve_rao` | `SubnetTAO`. Dynamic info calls this `tao_in`. It is the reserve, not the per-block injection |
| `alpha_reserve_rao` | `SubnetAlphaIn` |
| `alpha_outstanding_rao` | `SubnetAlphaOut` |
| `tao_in_emission_rao` | Per-block TAO injection |
| `alpha_in_emission_rao` | Per-block alpha injection into the pool |
| `alpha_out_emission_rao` | Per-block alpha directed to participants |
| `pending_alpha_emission_rao` | Pending participant alpha accumulator |
| `pending_root_emission_rao` | Pending root emission field from dynamic info |
| `volume_counter` | Raw `SubnetVolume` |
| `moving_price_bits` | I96F32 bit integer |
| `gamma_price_bits` | `SubnetGammaPrice` bits, NULL if the item does not exist |
| `quote_weight_bits` | Balancer quote weight integer |
| `fee_rate` | `Swap.FeeRate` |
| `spot_price_rao` | Runtime spot, rao of TAO per alpha |
| `dynamic_info` | Unmodified runtime object |

## alpha_price_history

| Column | Meaning |
| --- | --- |
| `price_rao_per_alpha` | Runtime integer |
| `source` | `swap_runtime` |

## tao_price_history

| Column | Meaning |
| --- | --- |
| `provider` | `coingecko` or a later provider id |
| `observed_at` | Timestamp the provider assigned |
| `price_usd` | TAO in USD |
| `market_cap_usd` | Provider market cap for TAO the asset |
| `volume_usd` | Provider reported exchange volume |
| `retrieved_at` | When BTIS fetched it |
| `raw` | Provider payload |

## market_transactions

| Column | Meaning |
| --- | --- |
| `tx_type` | `alpha_buy`, `alpha_sell`, `root_stake_add`, `root_stake_remove`, `stake_transfer` |
| `coldkey` | Event coldkey |
| `hotkey` | Event hotkey |
| `tao_rao` | Raw tao field |
| `alpha_rao` | Raw alpha field |
| `fee_rao` | Raw fee field |
| `tao_gross_rao` | Formula output |
| `alpha_gross_rao` | Formula output |
| `fee_asset` | `TAO`, `ALPHA`, or NULL |
| `formula_version` | Parser version |
| `spot_price_rao` | Spot at the same block when already stored |

## market_candles

| Column | Meaning |
| --- | --- |
| `candle_basis` | `spot_state` or `executed_trade` |
| `interval` | `1m`, `5m`, `15m`, `1h`, `4h`, `24h`, `7d`, `30d` |
| `bucket_start` | UTC floor |
| `open_price_rao` | Basis-specific open. NULL when no points |
| `high_price_rao` | |
| `low_price_rao` | |
| `close_price_rao` | |
| `buy_tao_rao` | Execution basis only |
| `sell_tao_rao` | Execution basis only |
| `buy_alpha_rao` | Execution basis only |
| `sell_alpha_rao` | Execution basis only |
| `trade_count` | Execution basis |
| `volume_counter_delta` | Spot basis. Raw counter change |
| `vwap_numerator_rao` | Execution basis, TAO side |
| `vwap_denominator_rao` | Execution basis, alpha side |

## wallet_addresses

| Column | Meaning |
| --- | --- |
| `ss58` | Public address |
| `first_seen_block` | First event or snapshot |
| `last_seen_block` | Latest |

## wallet_balance_snapshots

| Column | Meaning |
| --- | --- |
| `free_tao_rao` | Free balance from the balances read |
| `source` | `balances_account` |

## wallet_transactions

| Column | Meaning |
| --- | --- |
| `from_ss58` | `Balances.Transfer.from` |
| `to_ss58` | `Balances.Transfer.to` |
| `amount_rao` | `amount` |
| `transfer_kind` | `balances_transfer` |

## wallet_stake_positions

| Column | Meaning |
| --- | --- |
| `stake_rao` | Alpha rao, or TAO rao on root |
| `spot_value_rao` | Stake times spot, excluding exit slippage |
| `is_registered` | Runtime flag when the stake API provided it |

## capital_flows

| Column | Meaning |
| --- | --- |
| `user_buy_tao_rao` | Net TAO into AMM buys |
| `user_sell_tao_rao` | TAO paid out on AMM sells |
| `user_net_tao_rao` | Buy net minus sell proceeds |
| `user_buy_alpha_rao` | Alpha received on buys |
| `user_sell_alpha_rao` | Gross alpha sold |
| `root_stake_tao_rao` | Root stake changes in TAO rao |
| `transfer_tao_equivalent_rao` | Non-swap stake movements |
| `reserve_delta_tao_rao` | End reserve minus start reserve |
| `protocol_residual_tao_rao` | Reserve delta minus user net |
| `emission_tao_in_rao` | Sum of per-block TAO injection |
| `emission_alpha_in_rao` | Sum of per-block alpha injection |
| `emission_alpha_out_rao` | Sum of per-block participant alpha |
| `relative_strength` | Share of user net TAO, NULL if coverage is incomplete |
| `rotating_wallet_count` | Coldkeys with buy and sell on different lifecycles |
| `formula_version` | |

## subnet_emissions

Per-block copy of the three emission fields and the pending accumulators, plus `distribution_event_count` for emission-related events in that block.

## technical_indicators

| Column | Meaning |
| --- | --- |
| `indicator` | `sma`, `ema`, `rsi`, `macd`, `bollinger_mid`, `bollinger_upper`, `bollinger_lower`, `atr`, `vwap` |
| `parameter_set` | Canonical parameters, for example `{"length":20}` |
| `value` | NUMERIC result, NULL when undefined |
| `inputs_ready` | True when the window was full |

## whale_events

| Column | Meaning |
| --- | --- |
| `wallet` | Coldkey or transfer address |
| `lifecycle_id` | NULL for a pure TAO transfer |
| `block_number` | |
| `event_index` | Evidence event |
| `event_type` | `large_transfer`, `large_buy`, `large_sell`, `accumulation`, `distribution`, `subnet_entry`, `subnet_exit`, `owner_activity` |
| `tao_rao` | Amount in TAO rao |
| `alpha_rao` | Amount in alpha rao |
| `value_tao_rao` | Spot-marked value |
| `threshold_name` | `absolute_tao`, `reserve_fraction`, `percentile`, `price_impact` |
| `threshold_value` | NUMERIC threshold used |
| `severity` | `info`, `watch`, `high`, `critical` |
| `reason` | Short stable code |
| `evidence` | JSON with formula inputs |

## market_anomalies

| Column | Meaning |
| --- | --- |
| `detector` | Stable name |
| `method` | `percent_change`, `zscore`, `mad`, `percentile`, `sma_distance`, `volume_ratio` |
| `parameters` | Window and thresholds |
| `observed_value` | NUMERIC |
| `threshold` | NUMERIC |
| `severity` | |
| `bucket_start` | |
| `evidence` | Input ids and values |
| `status` | `open` or `superseded` |

## trading_features

One row per lifecycle, interval, `as_of_block`, and `feature_version`. Feature columns:

- Price: `open_rao`, `high_rao`, `low_rao`, `close_rao`, `simple_return`, `log_return`, `momentum`, `volatility`, `relative_performance`
- Volume: `buy_volume_rao`, `sell_volume_rao`, `total_volume_rao`, `buy_sell_ratio`, `relative_volume`, `volume_momentum`
- Liquidity: `tao_reserve_rao`, `alpha_reserve_rao`, `reserve_growth`, `price_impact`, `slippage_rao`, `executable_buy_price_rao`, `executable_sell_price_rao`
- Flows: `net_flow_rao`, `flow_momentum`, `flow_acceleration`, `relative_strength`
- Indicators: the indicator values at this `as_of`, NULL for VWAP without trades
- Wallet: `whale_buy_count`, `whale_sell_count`, `whale_buy_rao`, `whale_sell_rao`, `whale_net_rao`, `concentration`

Bookkeeping columns: `available_at`, `availability_basis` (`block_time` or `ingest_time`), `source_max_block`, `quality_flags`.

`concentration` is the share of `alpha_outstanding` held by the top configured coldkeys among wallets BTIS has snapshotted. It is NULL when the snapshot coverage flag says the top set is incomplete. It is not estimated.

## collection_checkpoints

| Column | Meaning |
| --- | --- |
| `stream` | `live_blocks`, `backfill_<job>`, `analytics_<stage>` |
| `last_block` | Last committed height or cursor |
| `last_hash` | Hash required for the parent check on `live_blocks` |
| `spec_version` | Spec of that block |
| `updated_at` | Commit time |

## runtime_upgrades

| Column | Meaning |
| --- | --- |
| `code_updated_block` | Block holding `System.CodeUpdated`. NULL when the label changed without an observed `CodeUpdated` |
| `first_block` | First block executed by the new runtime. NULL until that block is stored |
| `from_spec` | Runtime that executed `code_updated_block`, or the block before `first_block` |
| `to_spec` | Runtime that executed `first_block`. NULL until that block is stored |
| `spec_name` | `System.LastRuntimeUpgrade.spec_name` |
| `source` | `live` or `backfill` |
| `detected_at` | Insert time |

## collection_jobs

| Column | Meaning |
| --- | --- |
| `source` | `archive`, `coingecko`, `taostats`, `local_file` |
| `kind` | `blocks`, `pool_state`, `tao_usd`, `external_pools` |
| `start_block` / `end_block` | Requested span. Time spans are stored as `start_time` / `end_time` too |
| `cursor` | Next block or timestamp |
| `status` | `queued`, `running`, `paused`, `completed`, `blocked` |
| `attempt` | Count |
| `next_run_at` | Backoff deadline |
| `last_error` | Exception class and message, secrets redacted |

## data_quality_reports

| Column | Meaning |
| --- | --- |
| `stream` | Producer |
| `window_start` / `window_end` | Inclusive span |
| `missing_count` | |
| `duplicate_count` | |
| `stale_count` | |
| `conflict_count` | |
| `unsupported_count` | |
| `created_at` | |

## data_quality_issues

| Column | Meaning |
| --- | --- |
| `issue_code` | `missing_block`, `duplicate`, `bad_timestamp`, `negative_amount`, `stale`, `reserve_reconcile`, `runtime_unsupported`, `provider_discrepancy`, `parser_unsupported`, `incomplete_window` |
| `severity` | |
| `object_type` | Table or stream name |
| `object_key` | Natural key JSON |
| `raw` | Payload kept for repair |
| `status` | `quarantined`, `resolved`, `ignored` |
| `detail` | Human-readable, no secrets |

Quarantine is this table. Typed market rows are not inserted for quarantined events.

## system_health

| Column | Meaning |
| --- | --- |
| `process` | `live`, `backfill`, `analytics`, `api` |
| `sampled_at` | |
| `chain_connected` | |
| `finalized_height` | Latest seen |
| `committed_height` | Latest checkpoint |
| `lag_blocks` | Difference |
| `database_ok` | |
| `cpu_ratio` | Process CPU |
| `rss_bytes` | |
| `disk_free_bytes` | Data directory volume |
| `last_error` | Class name |

## Views for the API

Phase 13 may add views. They are read models over these tables and are not extra sources of truth:

- `api_open_subnets`
- `api_latest_prices`
- `api_collection_status`

Column names in views match the table columns so the dictionary stays the one list of meanings.
