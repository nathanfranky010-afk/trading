# API reference

Two FastAPI apps read the warehouse. Neither calls the chain on the request path.

| App | Module | Bind | Database |
| --- | --- | --- | --- |
| Research pages, `/v1` JSON, and `/desk` | `app.api.research:app` | `127.0.0.1:8766` | `BTIS_RESEARCH_DATABASE_URL`, else `BTIS_TEST_DATABASE_URL` |
| Warehouse JSON | `app.api.main:app` | `127.0.0.1:8080` (`api.host` and `api.port` in `config/base.yaml`) | `BTIS_DATABASE_URL_READER` |

```bash
python -m uvicorn app.api.research:app --host 127.0.0.1 --port 8766
python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8080
```

Both refuse to start without `BTIS_AUTH_SECRET` (at least 32 characters). Pages use a session cookie. `/v1` and the warehouse routes also accept `Authorization: Bearer btis_...`. A missing credential is a redirect to `/login` on pages and `401` on JSON routes. `/health` on the warehouse app stays public. `/docs`, `/redoc`, and `/openapi.json` require an admin.

Settings and paper writes are refused unless the database name ends with `_test`.

## Market desk

`GET /desk` on the research app serves files from `desk/build`. The directory is gitignored. From a fresh clone, build it before opening the page:

```bash
cd desk
npm ci
npm run build
```

`npm test` runs the cohort filter tests. `npx tsc --noEmit` and `npm run svelte-check` typecheck the sources. FastAPI rejects a path that escapes `desk/build`.

## Warehouse JSON

Implemented in `app/api/service.py`.

- JSON only.
- The connection is `BTIS_DATABASE_URL_READER`.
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

## Research app

Implemented in `app/api/app.py` and served by `app.api.research:app`. HTML pages are server-rendered. `/v1` routes return JSON. Amounts stay decimal strings. A missing analytics checkpoint is `503`. A missing stream checkpoint is `409`.

### Pages

| Method | Path | What it shows |
| --- | --- | --- |
| GET | `/` | Research home |
| GET | `/dashboard` | Analytics dashboard |
| GET | `/btss` | Signals |
| GET | `/btss/settings` | Strategy configuration library |
| GET | `/btss/settings/{name}` | One strategy's fields |
| POST | `/btss/settings/{name}` | Check or save a research configuration. Stays `UNVALIDATED` |
| GET | `/btss/learning` | Closed learning gate |
| POST | `/btss/learning` | Record a blocked search, or cancel one. An objective coefficient is refused |
| GET | `/btss/compare` | Stored configurations. Does not name a winner |
| GET | `/btbs` | Backtests |
| GET | `/btrs` | Risk decisions |
| GET | `/btps` | Paper log |
| POST | `/paper/settings` | Paper policy on a `_test` database |
| POST | `/paper/review` | Paper review. Does not enable execution |
| GET | `/btes` | Dry-run execution records |
| GET | `/readiness` | Stored coverage and the latest contiguous segment |
| GET | `/desk` | Market desk (`desk/build`) |
| GET | `/login`, POST `/login` | Session sign-in |
| GET | `/admin` | Token administration (admin) |
| POST | `/admin/tokens` | Create a bearer token |
| POST | `/admin/tokens/{token_id}/revoke` | Revoke a bearer token |

### JSON reads

`GET /v1/market/overview`, `GET /v1/market/screen`, `GET /v1/market/pin`, `GET /v1/desk/names`, `GET /v1/desk/tao-usd`, `GET /v1/subnets/{netuid}/analysis`, `GET /v1/indicators`, `GET /v1/flows/analysis`, `GET /v1/whales/analysis`, `GET /v1/liquidity`, `GET /v1/correlations`, `GET /v1/regimes`, `GET /v1/rankings/opportunities`, `GET /v1/rankings/opportunities/{lifecycle_id}`, `GET /v1/alerts`, `GET /v1/coverage`, `GET /v1/candles`.

Strategies and signals: `GET /v1/strategies`, `GET /v1/strategies/{strategy_id}/versions`, `GET /v1/strategy-runs`, `GET /v1/signals`, `GET /v1/signals/{signal_id}/factors`, `GET /v1/signals/{signal_id}/outcomes`, `GET /v1/signals/{signal_id}/history`.

Backtests: `GET /v1/backtests`, `GET /v1/backtests/compare`, `GET /v1/backtests/{run_id}`, and `.../metrics`, `.../equity`, `.../trades`, `.../warnings`, `.../manifest`.

Strategy settings: `GET /v1/strategy-settings`, `GET /v1/strategy-settings/{name}`, `GET /v1/strategy-settings/{name}/history`.

### JSON writes

These stay on the research database and do not validate a strategy or enable execution.

| Method | Path |
| --- | --- |
| POST | `/v1/strategy-settings/{name}` |
| POST | `/v1/strategy-settings/{name}/validate` |
| POST | `/v1/strategy-settings/{name}/versions` |
| POST | `/v1/strategy-settings/{name}/select` |
| POST | `/v1/strategy-settings/{name}/evaluate` |
| POST | `/v1/strategy-settings/{name}/compare` |
