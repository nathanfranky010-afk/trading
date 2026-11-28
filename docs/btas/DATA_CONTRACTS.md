# BTAS data contracts

Authoritative market facts stay in the BTIS tables. BTAS does not copy blocks, events, reserves, or trades into parallel tables. New tables hold research outputs that have no BTIS home. Schema `btis`, UTC `timestamptz`, rao and ratios as `NUMERIC`, NULL for unobserved. No `DOUBLE PRECISION` for these facts. Writes are idempotent on the primary key. Partitioning is not proposed for Phase 02: the first spans are short, and indexes on `(as_of_block)` and `(lifecycle_id, as_of_block)` are enough to revisit.

Production is still Alembic `0001`. Phase 02 migrations come after approval and after a decision on applying `0002`.

## Inputs BTAS reads

| Table | Contract |
| --- | --- |
| `blocks` | Contiguous finalized heights. Parent chain is the continuity check |
| `subnet_lifecycles` | Identity is `id`. Netuid may be reused only by ending one row and opening another |
| `subnet_pool_snapshots` | Reserves and emissions. `spot_price_rao` is the spot series when filled. JSON `moving_price` is not a substitute |
| `alpha_price_history` | Optional spot source `swap_runtime`, when a repair writes it |
| `tao_price_history` | TAO/USD. USD outputs wait for rows |
| `market_transactions` | Classified buys and sells only. Fee-0 transfers are not trades |
| `market_candles` | `basis` separates spot from `executed_trade`. Empty execution buckets stay NULL |
| `capital_flows` | Formula `capital-flow-spec491-v1` |
| `whale_events` | Evidence rows. They do not assert common ownership |
| `trading_features` | Point-in-time. A missing input stays NULL |
| `technical_indicators` | One row per lifecycle, interval, bucket, indicator, and parameter set. `method_version` and `as_of_block` name `btas-indicators-v1` and the block that closed the bucket. A repeat write updates that row |
| `data_quality_issues` | Blocks a score when the issue covers an input the score uses |

## Proposed tables

Names match the mission list. Columns below are the minimum contract. Phase 02 turns them into a migration after approval.

### `market_overviews`

Primary key `(window, bucket_start)`.

`window` is one of `5m`, `15m`, `1h`, `4h`, `24h`, `7d`, `30d`. `bucket_start` is the UTC floor of that duration. `as_of_block`, `coverage_start_block`, `coverage_end_block`, `observed` boolean. Metrics that lack inputs are NULL: `tao_usd_return`, `advancing_count`, `declining_count`, `executed_volume_tao_rao`, `net_flow_tao_rao`, `volatility`, `liquidity_tao_rao`, `concentration`. `model_version` text. No estimated field shares a column with an observed field.

### `subnet_analysis_snapshots`

Primary key `(lifecycle_id, as_of_block)`.

Foreign key to `subnet_lifecycles`. `netuid` is stored as a label, not the identity. `market_kind`. Price, reserve, emission, volume, drawdown, and age columns are NULL when the source row is NULL. `fundamental_source` and `fundamental_observed_at` are NULL when no fundamental source was read. Root rows are not inserted.

### `liquidity_estimates`

Primary key `(lifecycle_id, block_number, direction, size_rao, model_version)`.

`direction` is `tao_to_alpha` or `alpha_to_tao`. `size_rao` is the configured order size. Quote fields are the runtime integers: output, fee, slippage. `price_impact` uses the BTIS definition `quote.tao_slippage / Q` when the runtime returned those integers. `quoted_at`, `stale` boolean. A failed or unsupported market inserts no fabricated price. It inserts a row with NULL quotes and `stale` true only when the attempt was recorded. Otherwise it inserts nothing.

### `subnet_correlations`

Primary key `(lifecycle_a, lifecycle_b, basis, window, as_of_block, method)`.

`method` is `pearson` or `spearman`. `basis` is `alpha_tao` or `alpha_usd`. `observations` is the pair count. `coefficient` is NULL below the configured minimum. The pair is stored once, with `lifecycle_a < lifecycle_b`.

### `market_regimes`

Identity primary key. A global row has `lifecycle_id` NULL, and PostgreSQL cannot put that NULL inside a primary key. Uniqueness is two indexes: `(scope, lifecycle_id, as_of_block, model_version)` where the lifecycle is present, and `(scope, as_of_block, model_version)` where it is NULL.

`scope` is `global` or `subnet`. A subnet row requires a lifecycle. `label` is `bullish`, `bearish`, `sideways`, `high_volatility`, or `uncertain`. `confidence` and `evidence` JSON record the rules that fired. `volatility_label` is a separate column when volatility is not the main label.

### `opportunity_scores`

Primary key `(lifecycle_id, as_of_block, score_version)`.

`score` is `NUMERIC` from 0 to 100, or NULL when the row is an exclusion. `excluded_reason` is NULL on a published score. `rank` is computed among rows that are not excluded at that `as_of_block`. `coverage` JSON lists which factors were present. Weights are not rescaled.

### `score_components`

Primary key `(lifecycle_id, as_of_block, score_version, factor)`.

`weight_pct` is the configured percentage. `factor_score` is 0–100 or NULL. `contribution` is NULL when the factor is NULL. `evidence` JSON points at source primary keys.

### `analysis_alerts`

Primary key `(alert_key, opened_at)`.

`alert_key` is a stable identity for the condition. A repeat inside the cooldown does not insert another open row. `evidence`, `as_of_block`, `closed_at`. The alert row itself has no delivery column.

### `alert_deliveries`

Primary key `(alert_key, opened_at, destination)`.

One row per alert and destination. `destination` for this sender is `telegram`. `status` is `pending`, `sent`, or `failed`. `attempt_count` stops at 3. `sent_at` is set only after Telegram accepts the message. `next_attempt_at` holds the backoff. The upgrade creates the table if it is missing and does not rewrite `analysis_alerts`.

The Telegram body is five plain-text lines: `type`, `subnet`, `value`, `block`, and `time`. `type` is `evidence.type` when that key is set, otherwise `alert_key`. `subnet` is `evidence.netuid` or `evidence.subnet`. `value` is `evidence.value`. `block` is `as_of_block`. `time` is `opened_at` in UTC. A missing subnet or value is left blank.

## Handoff files

`btis-handoff` does not write the database. It writes `opportunity_scores.csv`, `opportunity_scores.parquet`, `score_components.csv`, `score_components.parquet`, and `manifest.json` under `exports/btas` (or `BTIS_HANDOFF_DIR`). Rows with `as_of_block` after the cutoff are omitted. The manifest records `btas-handoff-v1`, the score versions present, the block and time range, coverage counts, and the SHA-256 of each data file. `exports/` is gitignored.

## Versions

`model_version` and `score_version` are explicit strings. The initial score version name, once the missing normalization method is chosen, will not reuse `features-spec491-v1`. Changing a weight or a factor formula creates a new version and leaves old rows in place.
