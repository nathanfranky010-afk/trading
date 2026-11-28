# BTAS API reference

BTAS extends the existing FastAPI app. It does not start a second server. Bind stays `127.0.0.1`. The database role stays `btis_reader`. OpenAPI remains `/openapi.json` and `/docs`.

The error document stays:

```json
{"error": {"code": "invalid_argument", "message": "", "details": {}}}
```

Codes already implemented: `invalid_argument` 400, `not_found` 404, `coverage_gap` 409, `validation` 422, `not_ready` 503. Limit stays 1–1000. Cursors stay the opaque base64 JSON `{"v": value}`. Rao fields stay decimal strings. `consistent=true` still requires an `analytics_%` checkpoint or returns 503. That rule already blocks readers when analysis has not checkpointed, which matches the empty derived tables.

## Routes to add after approval

All are GET. None call the chain.

| Path | Returns |
| --- | --- |
| `/v1/market/overview` | One window of `market_overviews`, plus coverage |
| `/v1/subnets/{netuid}/analysis` | Latest snapshot for the open lifecycle, or 404 |
| `/v1/indicators` | Existing indicator route’s BTAS version filter |
| `/v1/flows/analysis` | Flow rows with the formula version |
| `/v1/whales/analysis` | Whale rows and the threshold that selected them |
| `/v1/liquidity` | Quotes for one lifecycle |
| `/v1/correlations` | Matrix for one basis and window |
| `/v1/regimes` | Global and subnet labels with evidence |
| `/v1/rankings/opportunities` | Scores that are not excluded, ordered by rank |
| `/v1/rankings/opportunities/{lifecycle_id}` | Components and exclusions |
| `/v1/alerts` | Open alerts |
| `/v1/coverage` | Existing coverage route, extended with BTAS checkpoints |

Existing routes under the current service stay. BTAS does not replace `/rankings`, `/candles`, `/flows`, `/whales`, `/features`, or `/coverage`. Where the current route already returns the underlying BTIS row, the new path returns the research row and points at the source ids.

Query parameters follow the current API: `limit`, `cursor`, `sort` from an allow-list, `consistent`, plus `window`, `lifecycle_id`, and `as_of_block` where the table has them. Unknown sort is 400. A window with no stored buckets is 409 `coverage_gap`, not an empty list that looks complete. An empty list is reserved for a covered window that produced no rows.

No request body writes a score or sends a notification. There is no buy or sell route.

These GET paths are served by `app/api/app.py`. There is no request body that writes a score, and no route that sends a notification. Telegram delivery is a worker, not an HTTP route, and `btas.alerts.telegram.enabled` defaults to false. `btas.alert_cooldown_seconds` defaults to 3600. `record_alert` still accepts an explicit cooldown from the caller. When that value is omitted, an open alert is not copied and no duration is invented. Setup is in `docs/btas/TELEGRAM.md`.
