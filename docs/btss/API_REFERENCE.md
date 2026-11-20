# API reference

BTSS reads are GET routes on the existing app. The error document is:

```json
{"error": {"code": "not_ready", "message": "", "details": {}}}
```

Codes in use: `invalid_argument` 400, `not_found` 404, `coverage_gap` 409, `validation` 422, `not_ready` 503.

The registered GET routes are:

| Path | Returns |
| --- | --- |
| `/v1/strategies` | Registry and status |
| `/v1/strategies/{id}/versions` | Code and config hashes |
| `/v1/signals` | Signals for a lifecycle, action, and status |
| `/v1/signals/{id}/factors` | Factor rows |
| `/v1/signals/{id}/outcomes` | Pending and closed horizons |
| `/v1/signals/{id}/history` | Append-only state rows |
| `/v1/strategy-runs` | Run rows |
| `/btss` | Server-rendered signal page |

There is no POST that creates an order, signs, or broadcasts. `execution_enabled` is false in every payload. Scores are not labeled as probabilities. A missing `btss_registry` checkpoint returns `not_ready`. A checkpoint with no matching rows returns an empty list. Timestamps are UTC. Reference price and entry quote are separate fields.

`/btss` is a GET form. The only control is Apply filters. The page states that the rows are research signals and not trading instructions. `/dashboard` remains the BTAS research view.
