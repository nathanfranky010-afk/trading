# API reference

Design for the Phase 13 FastAPI service. No routes are implemented in Phase 01.

## Binding and format

- Host `127.0.0.1`, port `8080`, both configurable.
- JSON only.
- Database role `btis_reader`.
- No chain calls on the request path.
- OpenAPI served at `/openapi.json` and `/docs`.
- Times in ISO-8601 UTC. Integers that may exceed 2^53 are JSON strings. The suffix `_rao` and `_bits` always use strings. USD and ratios use decimal strings.

## Errors

HTTP status plus:

```json
{"error": {"code": "not_found", "message": "No open lifecycle for netuid 9999", "details": {}}}
```

| Status | `code` |
| --- | --- |
| 400 | `invalid_argument` |
| 404 | `not_found` |
| 409 | `coverage_gap` when the caller asked for a range the warehouse marks incomplete and `allow_partial` is false |
| 422 | validation failure from the schema |
| 503 | `not_ready` when the read model has no checkpoint yet |

## Pagination, filter, sort

Collections accept `limit` (default 100, max 1000) and `cursor`. The cursor is an opaque string. Responses include `next_cursor` or null.

Common filters: `netuid`, `lifecycle_id`, `market_kind`, `start`, `end`, `interval`. Sorts are an allow-list per route, defaulting to time descending. Unknown sort fields return `invalid_argument`.

## Routes

### `GET /health`

Process up, database ping, latest `system_health` sample. `200` when the API can read. Body includes `chain_connected` and `lag_blocks` from the latest sample so a caller can see a stale collector without the API itself failing.

### `GET /collection/status`

Checkpoints, active jobs, lag, last error class, backfill cursors. `runtime_upgrades` lists each recorded upgrade: `code_updated_block`, `first_block`, `from_spec`, `to_spec`, `spec_name`, and `source`. NULL fields were not observed.

### `GET /subnets`

Open lifecycles. Query `market_kind=alpha_amm|root|all`, default `alpha_amm`.

### `GET /subnets/{netuid}`

Current projection plus lifecycle id, registration block, and end block if the latest lifecycle is closed. `include=history` adds metadata changes.

### `GET /rankings`

Query `by=spot_price|tao_reserve|user_net_flow|trade_volume` and `interval`. Root is omitted unless `market_kind=root`. Incomplete buckets are excluded and counted in `coverage`.

### `GET /prices`

`alpha_price_history` and, with `quote=usd`, the as-of TAO/USD join. The response labels `price_kind=spot` and includes `spec_version`.

### `GET /candles`

Requires `basis=spot_state|executed_trade` and `interval`. Execution candles do not include spot OHLC.

### `GET /volume`

Execution buy, sell, and total for a lifecycle and interval. A second object `chain_counter` exposes `volume_counter_delta` when requested with `include=counter`.

### `GET /reserves`

Pool snapshot series.

### `GET /flows`

`capital_flows` rows, including residual and emission columns.

### `GET /whales`

`whale_events` with severity and threshold filters.

### `GET /wallets/{ss58}`

Transfers, stake events, and the latest balance and positions BTIS stored. The payload says `coverage=watched` because balances are not collected for every account.

### `GET /anomalies`

Filters on detector, severity, status. Description field on the collection is the fixed sentence: "Research signals. Not trading instructions."

### `GET /indicators`

One indicator and parameter set per request.

### `GET /features`

Feature rows for a lifecycle, interval, and `feature_version`. `as_of` is required so a caller cannot pull a mixed-time dump by accident.

### `GET /coverage`

Per dataset: minimum block, maximum block, missing count, unsupported count, provider.

### `GET /quality`

Recent `data_quality_reports` and open issue counts by `issue_code`.

## Consistency

List and detail routes read a repeatable-read transaction pinned to the latest analytics checkpoint advertised in `/collection/status` when `consistent=true` (the default). `consistent=false` reads the latest committed facts and returns the checkpoint it actually saw.
